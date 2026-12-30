from __future__ import annotations

import logging
from datetime import timedelta
from decimal import Decimal
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import utc_now
from app.models.poi import POI
from app.services.geo_utils import (
    SearchArea,
    bearing_degrees,
    haversine_meters,
    point_in_any_polygon,
)

logger = logging.getLogger(__name__)

POI_CACHE_TTL_DAYS = 7
MIN_FRESH_CACHE_POIS = 25

CATEGORY_WEIGHTS: dict[str, dict[str, float]] = {
    "car": {
        "castle": 4.0,
        "viewpoint": 4.0,
        "waterfall": 3.5,
        "museum": 3.0,
        "monument": 3.0,
        "volcano": 3.5,
        "gorge": 3.5,
        "archaeological_site": 3.0,
        "ruins": 2.5,
        "manor": 2.5,
        "fort": 2.5,
        "peak": 2.5,
        "cave_entrance": 2.5,
        "attraction": 2.5,
        "mountain_pass": 3.0,
        "village": 2.0,
    },
    "motorcycle": {
        "mountain_pass": 5.0,
        "viewpoint": 4.5,
        "gorge": 4.0,
        "waterfall": 3.5,
        "castle": 3.5,
        "volcano": 3.5,
        "peak": 3.0,
        "ruins": 2.5,
        "monument": 2.5,
        "fort": 2.5,
        "village": 2.5,
        "attraction": 2.0,
        "cave_entrance": 2.0,
        "museum": 1.5,
    },
    "bike": {
        "viewpoint": 4.5,
        "waterfall": 4.0,
        "village": 3.5,
        "castle": 3.0,
        "monument": 3.0,
        "gorge": 3.5,
        "peak": 2.0,
        "mountain_pass": 2.5,
        "ruins": 2.5,
        "archaeological_site": 2.5,
        "attraction": 2.5,
        "museum": 2.0,
        "cave_entrance": 2.0,
    },
}


def _classify_osm_tags(tags: dict[str, Any]) -> str:
    if tags.get("mountain_pass") == "yes":
        return "mountain_pass"
    if tags.get("waterway") == "waterfall" or tags.get("natural") == "waterfall":
        return "waterfall"
    for key in ("tourism", "historic", "natural"):
        val = tags.get(key)
        if isinstance(val, str) and val:
            return val
    if tags.get("place") == "village":
        return "village"
    return "attraction"


def _build_overpass_query(bbox: list[float], include_villages_only: bool = False) -> str:
    min_lng, min_lat, max_lng, max_lat = bbox
    bb = f"{min_lat:.5f},{min_lng:.5f},{max_lat:.5f},{max_lng:.5f}"
    if include_villages_only:
        return (
            f"[out:json][timeout:60];\n"
            f"(\n"
            f'  node["place"="village"]["name"]({bb});\n'
            f");\n"
            f"out center tags 80;"
        )
    return (
        f"[out:json][timeout:60];\n"
        f"(\n"
        f'  nwr["tourism"~"^(viewpoint|attraction|museum)$"]["name"]({bb});\n'
        f'  nwr["historic"~"^(castle|monument|ruins|archaeological_site|manor|fort)$"]["name"]({bb});\n'
        f'  nwr["natural"~"^(peak|waterfall|volcano|cave_entrance|gorge)$"]["name"]({bb});\n'
        f'  nwr["waterway"="waterfall"]["name"]({bb});\n'
        f'  node["mountain_pass"="yes"]["name"]({bb});\n'
        f");\n"
        f"out center tags 200;"
    )


async def _query_overpass_mirrors(query: str) -> list[dict[str, Any]]:
    headers = {"User-Agent": settings.USER_AGENT}
    last_err: Exception | None = None
    async with httpx.AsyncClient(timeout=60.0, headers=headers) as client:
        for url in settings.OVERPASS_URLS:
            try:
                resp = await client.post(url, data={"data": query})
                resp.raise_for_status()
                data = resp.json()
                return data.get("elements") or []
            except Exception as exc:
                logger.warning("Overpass mirror failed (%s): %s", url, exc)
                last_err = exc
    if last_err is not None:
        logger.warning("All Overpass mirrors failed: %s", last_err)
    return []


async def _upsert_overpass_elements(db: AsyncSession, elements: list[dict[str, Any]]) -> list[POI]:
    now = utc_now()
    saved: list[POI] = []
    seen_keys: set[tuple[str, int]] = set()

    for elem in elements:
        osm_type = elem.get("type")
        osm_id = elem.get("id")
        tags = elem.get("tags") or {}
        name = (tags.get("name") or "").strip()
        if osm_type not in ("node", "way", "relation") or not isinstance(osm_id, int) or not name:
            continue

        key = (osm_type, osm_id)
        if key in seen_keys:
            continue
        seen_keys.add(key)

        lat = elem.get("lat")
        lng = elem.get("lon")
        if lat is None or lng is None:
            center = elem.get("center") or {}
            lat = center.get("lat")
            lng = center.get("lon")
        if lat is None or lng is None:
            continue

        category = _classify_osm_tags(tags)
        existing_stmt = select(POI).where(POI.osm_type == osm_type, POI.osm_id == osm_id)
        existing = (await db.execute(existing_stmt)).scalar_one_or_none()
        if existing is not None:
            existing.name = name[:255]
            existing.category = category[:64]
            existing.latitude = Decimal(f"{float(lat):.7f}")
            existing.longitude = Decimal(f"{float(lng):.7f}")
            existing.osm_tags = tags
            existing.cached_at = now
            saved.append(existing)
        else:
            poi = POI(
                osm_type=osm_type,
                osm_id=osm_id,
                name=name[:255],
                category=category[:64],
                latitude=Decimal(f"{float(lat):.7f}"),
                longitude=Decimal(f"{float(lng):.7f}"),
                osm_tags=tags,
                source="overpass",
                cached_at=now,
            )
            db.add(poi)
            saved.append(poi)

    if saved:
        await db.commit()
        for poi in saved:
            await db.refresh(poi)
    return saved


def _score_poi(poi: POI, transport_mode: str) -> float:
    weights = CATEGORY_WEIGHTS.get(transport_mode, CATEGORY_WEIGHTS["car"])
    score = weights.get(poi.category, 1.5)
    tags = poi.osm_tags or {}
    if tags.get("wikipedia") or tags.get("wikidata") or poi.wikipedia_url:
        score += 3.0
    if poi.image_url:
        score += 1.0
    return score


def _loop_sector_spread(
    pois: list[tuple[float, POI]],
    center_lat: float,
    center_lng: float,
    max_total: int = 30,
) -> list[POI]:
    """Spread candidate POIs evenly across 8 compass sectors (45° each) around the loop center."""
    far_pois: list[tuple[float, POI]] = []
    near_pois: list[tuple[float, POI]] = []
    for score, poi in pois:
        d = haversine_meters(center_lat, center_lng, float(poi.latitude), float(poi.longitude))
        if d >= 1000.0:
            far_pois.append((score, poi))
        else:
            near_pois.append((score, poi))

    pool = far_pois if len(far_pois) >= min(max_total, 12) else pois
    buckets: list[list[POI]] = [[] for _ in range(8)]
    for _, poi in sorted(pool, key=lambda pair: pair[0], reverse=True):
        brg = bearing_degrees(center_lat, center_lng, float(poi.latitude), float(poi.longitude))
        sector = int(brg // 45.0) % 8
        buckets[sector].append(poi)

    selected: list[POI] = []
    seen_ids: set[int] = set()
    round_idx = 0
    while len(selected) < max_total:
        added_this_round = False
        for sector in range(8):
            if round_idx < len(buckets[sector]):
                poi = buckets[sector][round_idx]
                if poi.id not in seen_ids:
                    selected.append(poi)
                    seen_ids.add(poi.id)
                    added_this_round = True
                    if len(selected) >= max_total:
                        return selected
        if not added_this_round:
            break
        round_idx += 1

    # Fill any remaining slots if far_pois ran short
    if len(selected) < max_total and near_pois:
        for _, poi in sorted(near_pois, key=lambda pair: pair[0], reverse=True):
            if poi.id not in seen_ids:
                selected.append(poi)
                seen_ids.add(poi.id)
                if len(selected) >= max_total:
                    break
    return selected


def _spatial_spread(pois: list[tuple[float, POI]], bbox: list[float], max_total: int = 30) -> list[POI]:
    min_lng, min_lat, max_lng, max_lat = bbox
    lng_span = max(0.01, max_lng - min_lng)
    lat_span = max(0.01, max_lat - min_lat)
    grid_size = 6
    cell_counts: dict[tuple[int, int], int] = {}
    selected: list[POI] = []
    overflow: list[POI] = []

    for _, poi in sorted(pois, key=lambda pair: pair[0], reverse=True):
        cx = min(grid_size - 1, max(0, int((float(poi.longitude) - min_lng) / lng_span * grid_size)))
        cy = min(grid_size - 1, max(0, int((float(poi.latitude) - min_lat) / lat_span * grid_size)))
        count = cell_counts.get((cx, cy), 0)
        if count < 2:
            selected.append(poi)
            cell_counts[(cx, cy)] = count + 1
            if len(selected) >= max_total:
                return selected
        else:
            overflow.append(poi)

    for poi in overflow:
        if len(selected) >= max_total:
            break
        selected.append(poi)
    return selected


async def fetch_candidate_pois(
    db: AsyncSession,
    area: SearchArea,
    transport_mode: str,
    avoid_polygons: list[dict[str, Any]],
    exclude_poi_ids: set[int] | None = None,
    max_candidates: int = 30,
) -> list[POI]:
    min_lng, min_lat, max_lng, max_lat = area.bbox
    fresh_cutoff = utc_now() - timedelta(days=POI_CACHE_TTL_DAYS)

    cached_stmt = select(POI).where(
        POI.latitude >= Decimal(f"{min_lat:.7f}"),
        POI.latitude <= Decimal(f"{max_lat:.7f}"),
        POI.longitude >= Decimal(f"{min_lng:.7f}"),
        POI.longitude <= Decimal(f"{max_lng:.7f}"),
        POI.cached_at >= fresh_cutoff,
    )
    cached_pois = list((await db.execute(cached_stmt)).scalars().all())

    if len(cached_pois) < MIN_FRESH_CACHE_POIS:
        elements = await _query_overpass_mirrors(_build_overpass_query(area.bbox))
        if len(elements) < 5:
            villages = await _query_overpass_mirrors(_build_overpass_query(area.bbox, include_villages_only=True))
            elements = elements + villages
        if elements:
            await _upsert_overpass_elements(db, elements)
            # Re-read all POIs in bbox
            all_stmt = select(POI).where(
                POI.latitude >= Decimal(f"{min_lat:.7f}"),
                POI.latitude <= Decimal(f"{max_lat:.7f}"),
                POI.longitude >= Decimal(f"{min_lng:.7f}"),
                POI.longitude <= Decimal(f"{max_lng:.7f}"),
            )
            cached_pois = list((await db.execute(all_stmt)).scalars().all())

    excluded = exclude_poi_ids or set()
    scored: list[tuple[float, POI]] = []
    for poi in cached_pois:
        if poi.id in excluded:
            continue
        lat = float(poi.latitude)
        lng = float(poi.longitude)
        if not area.contains(lat, lng):
            continue
        if avoid_polygons and point_in_any_polygon(lat, lng, avoid_polygons):
            continue
        scored.append((_score_poi(poi, transport_mode), poi))

    if not scored:
        return []
    if area.is_loop:
        return _loop_sector_spread(scored, area.center_lat, area.center_lng, max_total=max_candidates)
    return _spatial_spread(scored, area.bbox, max_total=max_candidates)
