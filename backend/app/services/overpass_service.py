from __future__ import annotations

import asyncio
import logging
import math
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
MIN_THEME_CACHE_POIS = 10
MIN_PER_THEME_CACHE_POIS = 6

THEME_PRIMARY_CATEGORIES: dict[str, set[str]] = {
    "forest": {"forest", "nature_reserve"},
    "countryside": {"village", "hamlet", "manor"},
    "big_cities": {"city", "museum", "cathedral"},
    "small_towns": {"town", "abbey"},
    "villages": {"village", "hamlet"},
    "sea": {"beach", "cliff", "cape", "bay", "lighthouse", "marina"},
    "mountains": {"peak", "ridge", "volcano", "gorge", "saddle", "mountain_pass"},
    "heritage": {"castle", "monument", "ruins", "archaeological_site", "manor", "fort", "abbey", "cathedral", "memorial", "museum"},
    "lakes_rivers": {"lake", "waterfall", "spring", "gorge"},
}

THEME_LABELS_FR: dict[str, str] = {
    "forest": "Forêt",
    "countryside": "Campagne",
    "big_cities": "Grandes villes",
    "small_towns": "Petites villes",
    "villages": "Villages",
    "sea": "Mer",
    "mountains": "Reliefs",
    "heritage": "Patrimoine",
    "lakes_rivers": "Lacs & rivières",
}

THEME_CATEGORIES: dict[str, set[str]] = {
    "forest": {"forest", "nature_reserve", "viewpoint", "waterfall", "cave_entrance"},
    "countryside": {"village", "hamlet", "manor", "castle", "viewpoint", "monument"},
    "big_cities": {"city", "museum", "monument", "attraction", "cathedral"},
    "small_towns": {"town", "museum", "castle", "monument", "attraction", "abbey"},
    "villages": {"village", "castle", "manor", "ruins", "abbey", "viewpoint"},
    "sea": {"beach", "cliff", "cape", "bay", "lighthouse", "marina", "viewpoint"},
    "mountains": {"peak", "ridge", "volcano", "gorge", "cliff", "saddle", "mountain_pass", "viewpoint", "waterfall"},
    "heritage": {"castle", "monument", "ruins", "archaeological_site", "manor", "fort", "abbey", "cathedral", "memorial", "museum"},
    "lakes_rivers": {"lake", "waterfall", "spring", "gorge", "viewpoint"},
}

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
    if tags.get("man_made") == "lighthouse":
        return "lighthouse"
    if tags.get("man_made") == "windmill":
        return "monument"
    if tags.get("leisure") == "marina":
        return "marina"
    if tags.get("leisure") == "nature_reserve" or tags.get("boundary") == "national_park":
        return "nature_reserve"
    if tags.get("landuse") == "forest" or tags.get("natural") == "wood":
        return "forest"
    if tags.get("water") == "lake" or tags.get("natural") == "water":
        return "lake"
    natural = tags.get("natural")
    if isinstance(natural, str) and natural in ("beach", "cliff", "cape", "bay", "peak", "ridge", "volcano", "cave_entrance", "gorge", "saddle", "spring"):
        return natural
    historic = tags.get("historic")
    if isinstance(historic, str) and historic:
        return historic
    tourism = tags.get("tourism")
    if isinstance(tourism, str) and tourism:
        return tourism
    place = tags.get("place")
    if place == "city":
        return "city"
    if place == "town":
        return "town"
    if place in ("village", "hamlet"):
        return "village"
    return "attraction"


def _theme_overpass_clauses(bb: str, themes: list[str]) -> list[str]:
    clauses: list[str] = []
    mapping: dict[str, list[str]] = {
        "forest": [
            f'  nwr["leisure"="nature_reserve"]["name"]({bb});',
            f'  nwr["landuse"="forest"]["name"]({bb});',
            f'  nwr["natural"="wood"]["name"]({bb});',
        ],
        "sea": [
            f'  nwr["natural"~"^(beach|cliff|cape|bay)$"]["name"]({bb});',
            f'  nwr["man_made"="lighthouse"]["name"]({bb});',
            f'  nwr["leisure"="marina"]["name"]({bb});',
        ],
        "big_cities": [
            f'  node["place"="city"]["name"]({bb});',
        ],
        "small_towns": [
            f'  node["place"="town"]["name"]({bb});',
        ],
        "villages": [
            f'  node["place"="village"]["name"]({bb});',
        ],
        "countryside": [
            f'  node["place"~"^(village|hamlet)$"]["name"]({bb});',
            f'  nwr["man_made"="windmill"]["name"]({bb});',
        ],
        "mountains": [
            f'  nwr["natural"~"^(peak|ridge|volcano|gorge|cliff|saddle)$"]["name"]({bb});',
        ],
        "heritage": [
            f'  nwr["historic"~"^(abbey|cathedral|memorial)$"]["name"]({bb});',
        ],
        "lakes_rivers": [
            f'  nwr["natural"="water"]["name"]({bb});',
            f'  nwr["natural"="spring"]["name"]({bb});',
        ],
    }
    seen: set[str] = set()
    for t in themes:
        for line in mapping.get(t, []):
            if line not in seen:
                seen.add(line)
                clauses.append(line)
    return clauses


def _build_overpass_query(
    bbox: list[float],
    include_villages_only: bool = False,
    themes: list[str] | None = None,
    theme_only: bool = False,
) -> str:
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
    if theme_only and themes:
        clauses = _theme_overpass_clauses(bb, themes)
        if clauses:
            body = "\n".join(clauses)
            return (
                f"[out:json][timeout:60];\n"
                f"(\n"
                f"{body}\n"
                f");\n"
                f"out center tags 120;"
            )
    base_clauses = [
        f'  nwr["tourism"~"^(viewpoint|attraction|museum)$"]["name"]({bb});',
        f'  nwr["historic"~"^(castle|monument|ruins|archaeological_site|manor|fort)$"]["name"]({bb});',
        f'  nwr["natural"~"^(peak|waterfall|volcano|cave_entrance|gorge)$"]["name"]({bb});',
        f'  nwr["waterway"="waterfall"]["name"]({bb});',
        f'  node["mountain_pass"="yes"]["name"]({bb});',
    ]
    if themes:
        base_clauses.extend(_theme_overpass_clauses(bb, themes))
    body = "\n".join(base_clauses)
    return (
        f"[out:json][timeout:60];\n"
        f"(\n"
        f"{body}\n"
        f");\n"
        f"out center tags 250;"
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


def _score_poi(poi: POI, transport_mode: str, themes: list[str] | None = None) -> float:
    weights = CATEGORY_WEIGHTS.get(transport_mode, CATEGORY_WEIGHTS["car"])
    score = weights.get(poi.category, 1.5)
    tags = poi.osm_tags or {}
    if tags.get("wikipedia") or tags.get("wikidata") or poi.wikipedia_url:
        score += 3.0
    if poi.image_url:
        score += 1.0
    if themes:
        wanted_cats: set[str] = set()
        for t in themes:
            wanted_cats.update(THEME_CATEGORIES.get(t, set()))
        if poi.category in wanted_cats:
            score += 5.0
        if (
            poi.category == "city"
            and "big_cities" not in themes
            and any(t in ("forest", "countryside", "villages") for t in themes)
        ):
            score -= 1.5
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


def _select_balanced_candidates(
    scored: list[tuple[float, POI]],
    area: SearchArea,
    active_themes: list[str],
    max_candidates: int,
) -> list[POI]:
    if not scored:
        return []
    if not active_themes:
        if area.is_loop:
            return _loop_sector_spread(scored, area.center_lat, area.center_lng, max_total=max_candidates)
        return _spatial_spread(scored, area.bbox, max_total=max_candidates)

    quota = max(4, min(10, max_candidates // (len(active_themes) + 1)))
    reserved: list[POI] = []
    seen_ids: set[int] = set()
    sorted_scored = sorted(scored, key=lambda pair: pair[0], reverse=True)

    for theme in active_themes:
        primary_cats = THEME_PRIMARY_CATEGORIES.get(theme, set())
        picked = 0
        for _, poi in sorted_scored:
            if poi.id in seen_ids or poi.category not in primary_cats:
                continue
            reserved.append(poi)
            seen_ids.add(poi.id)
            picked += 1
            if picked >= quota or len(reserved) >= max_candidates:
                break
        if len(reserved) >= max_candidates:
            return reserved[:max_candidates]

    remaining_slots = max_candidates - len(reserved)
    if remaining_slots <= 0:
        return reserved[:max_candidates]

    remaining_scored = [(score, poi) for score, poi in scored if poi.id not in seen_ids]
    if remaining_scored:
        if area.is_loop:
            extra = _loop_sector_spread(remaining_scored, area.center_lat, area.center_lng, max_total=remaining_slots)
        else:
            extra = _spatial_spread(remaining_scored, area.bbox, max_total=remaining_slots)
        reserved.extend(extra)
    return reserved[:max_candidates]


async def fetch_candidate_pois(
    db: AsyncSession,
    area: SearchArea,
    transport_mode: str,
    avoid_polygons: list[dict[str, Any]],
    exclude_poi_ids: set[int] | None = None,
    max_candidates: int = 30,
    themes: list[str] | None = None,
) -> list[POI]:
    min_lng, min_lat, max_lng, max_lat = area.bbox
    fresh_cutoff = utc_now() - timedelta(days=POI_CACHE_TTL_DAYS)
    active_themes = [t for t in (themes or []) if t in THEME_CATEGORIES]

    cached_stmt = select(POI).where(
        POI.latitude >= Decimal(f"{min_lat:.7f}"),
        POI.latitude <= Decimal(f"{max_lat:.7f}"),
        POI.longitude >= Decimal(f"{min_lng:.7f}"),
        POI.longitude <= Decimal(f"{max_lng:.7f}"),
        POI.cached_at >= fresh_cutoff,
    )
    cached_pois = list((await db.execute(cached_stmt)).scalars().all())
    refreshed = False

    if len(cached_pois) < MIN_FRESH_CACHE_POIS:
        elements = await _query_overpass_mirrors(_build_overpass_query(area.bbox, themes=active_themes or None))
        if len(elements) < 5:
            villages = await _query_overpass_mirrors(_build_overpass_query(area.bbox, include_villages_only=True))
            elements = elements + villages
        if elements:
            await _upsert_overpass_elements(db, elements)
            refreshed = True

    if refreshed:
        all_stmt = select(POI).where(
            POI.latitude >= Decimal(f"{min_lat:.7f}"),
            POI.latitude <= Decimal(f"{max_lat:.7f}"),
            POI.longitude >= Decimal(f"{min_lng:.7f}"),
            POI.longitude <= Decimal(f"{max_lng:.7f}"),
        )
        cached_pois = list((await db.execute(all_stmt)).scalars().all())

    if active_themes:
        missing_themes: list[str] = []
        for t in active_themes:
            primary_cats = THEME_PRIMARY_CATEGORIES.get(t, set())
            count = sum(
                1
                for p in cached_pois
                if p.category in primary_cats and area.contains(float(p.latitude), float(p.longitude))
            )
            if count < MIN_PER_THEME_CACHE_POIS:
                missing_themes.append(t)

        if missing_themes:
            theme_elements = await _query_overpass_mirrors(
                _build_overpass_query(area.bbox, themes=missing_themes, theme_only=True)
            )
            if theme_elements:
                await _upsert_overpass_elements(db, theme_elements)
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
        scored.append((_score_poi(poi, transport_mode, themes=active_themes or None), poi))

    return _select_balanced_candidates(scored, area, active_themes, max_candidates)


TRAFFIC_CONTROL_SAMPLE_STEP_M = 120.0
TRAFFIC_CONTROL_CHUNK_MAX_POINTS = 220
TRAFFIC_CONTROL_AROUND_M = 22
TRAFFIC_CONTROL_MAX_ROUTE_DIST_M = 14.0
TRAFFIC_SIGNAL_DEDUPE_M = 25.0
TRAFFIC_STOP_DEDUPE_M = 15.0


def _sample_polyline_points(
    coords: list[list[float]],
    step_meters: float = TRAFFIC_CONTROL_SAMPLE_STEP_M,
) -> list[tuple[float, float]]:
    """Sample (lat, lng) points along a [lng, lat] polyline for Overpass around queries."""
    if not coords:
        return []
    sampled: list[tuple[float, float]] = [(float(coords[0][1]), float(coords[0][0]))]
    accum = 0.0
    for i in range(1, len(coords)):
        prev_lng, prev_lat = float(coords[i - 1][0]), float(coords[i - 1][1])
        cur_lng, cur_lat = float(coords[i][0]), float(coords[i][1])
        accum += haversine_meters(prev_lat, prev_lng, cur_lat, cur_lng)
        if accum >= step_meters:
            sampled.append((cur_lat, cur_lng))
            accum = 0.0
    last_pt = (float(coords[-1][1]), float(coords[-1][0]))
    if sampled[-1] != last_pt:
        sampled.append(last_pt)
    return sampled


def _chunk_sampled_points(
    points: list[tuple[float, float]],
    max_points: int = TRAFFIC_CONTROL_CHUNK_MAX_POINTS,
) -> list[list[tuple[float, float]]]:
    if not points:
        return []
    if len(points) <= max_points:
        return [points]
    chunks: list[list[tuple[float, float]]] = []
    step = max(2, max_points - 1)
    idx = 0
    while idx < len(points):
        chunk = points[idx : idx + max_points]
        chunks.append(chunk)
        if idx + max_points >= len(points):
            break
        idx += step
    return chunks


def _nearest_polyline_segment(
    lat: float,
    lng: float,
    coords: list[list[float]],
) -> tuple[float, int]:
    """Return (min_distance_meters, segment_index) from (lat, lng) to [lng, lat] polyline."""
    if not coords:
        return (float("inf"), 0)
    if len(coords) == 1:
        return (haversine_meters(lat, lng, float(coords[0][1]), float(coords[0][0])), 0)

    cos_lat = math.cos(math.radians(lat))
    best_dist = float("inf")
    best_idx = 0
    for i in range(len(coords) - 1):
        ax, ay = float(coords[i][0]), float(coords[i][1])
        bx, by = float(coords[i + 1][0]), float(coords[i + 1][1])
        dx = (bx - ax) * cos_lat
        dy = by - ay
        len_sq = dx * dx + dy * dy
        if len_sq > 0.0:
            t = ((lng - ax) * cos_lat * dx + (lat - ay) * dy) / len_sq
            if t < 0.0:
                t = 0.0
            elif t > 1.0:
                t = 1.0
        else:
            t = 0.0
        px = ax + (bx - ax) * t
        py = ay + (by - ay) * t
        dist = haversine_meters(lat, lng, py, px)
        if dist < best_dist:
            best_dist = dist
            best_idx = i
    return (best_dist, best_idx)


def filter_and_dedupe_traffic_controls(
    elements: list[dict[str, Any]],
    leg_coords: list[list[float]],
    *,
    max_route_dist_m: float = TRAFFIC_CONTROL_MAX_ROUTE_DIST_M,
    signal_dedupe_m: float = TRAFFIC_SIGNAL_DEDUPE_M,
    stop_dedupe_m: float = TRAFFIC_STOP_DEDUPE_M,
) -> list[dict[str, Any]]:
    """Filter Overpass stop/traffic_signals nodes strictly onto a leg and dedupe per intersection."""
    if not elements or len(leg_coords) < 2:
        return []

    candidates: list[tuple[int, str, float, float]] = []
    seen_coords: set[tuple[str, int, int]] = set()
    for elem in elements:
        if not isinstance(elem, dict):
            continue
        tags = elem.get("tags") or {}
        highway = tags.get("highway")
        if highway == "stop":
            kind = "stop"
        elif highway == "traffic_signals":
            kind = "signal"
        else:
            continue

        lat_raw = elem.get("lat")
        lng_raw = elem.get("lon")
        if lat_raw is None or lng_raw is None:
            continue
        lat = float(lat_raw)
        lng = float(lng_raw)

        coord_key = (kind, int(round(lat * 1e6)), int(round(lng * 1e6)))
        if coord_key in seen_coords:
            continue
        seen_coords.add(coord_key)

        dist_m, seg_idx = _nearest_polyline_segment(lat, lng, leg_coords)
        if dist_m > max_route_dist_m:
            continue
        candidates.append((seg_idx, kind, lat, lng))

    candidates.sort(key=lambda item: item[0])
    deduped: list[dict[str, Any]] = []
    for seg_idx, kind, lat, lng in candidates:
        threshold = signal_dedupe_m if kind == "signal" else stop_dedupe_m
        is_dup = any(
            existing["k"] == kind
            and haversine_meters(lat, lng, existing["lat"], existing["lng"]) < threshold
            for existing in deduped
        )
        if is_dup:
            continue
        deduped.append(
            {
                "k": kind,
                "lat": round(lat, 6),
                "lng": round(lng, 6),
                "i": int(seg_idx),
            }
        )
    return deduped


def merge_traffic_controls(
    primary: list[dict[str, Any]],
    fallback_signals: list[dict[str, Any]],
    *,
    signal_dedupe_m: float = TRAFFIC_SIGNAL_DEDUPE_M,
) -> list[dict[str, Any]]:
    """Merge primary (Overpass) traffic controls with Valhalla node.traffic_signal fallbacks."""
    merged: list[dict[str, Any]] = list(primary)
    for sig in fallback_signals:
        if not isinstance(sig, dict):
            continue
        lat = float(sig["lat"])
        lng = float(sig["lng"])
        is_dup = any(
            item.get("k") == "signal"
            and haversine_meters(lat, lng, float(item["lat"]), float(item["lng"])) < signal_dedupe_m
            for item in merged
        )
        if is_dup:
            continue
        merged.append(
            {
                "k": "signal",
                "lat": round(lat, 6),
                "lng": round(lng, 6),
                "i": int(sig["i"]),
            }
        )
    merged.sort(key=lambda item: int(item.get("i", 0)))
    return merged


async def _query_overpass_traffic_controls(
    points: list[tuple[float, float]],
    timeout: float,
) -> list[dict[str, Any]]:
    if not points:
        return []
    coords_arg = ",".join(f"{lat:.5f},{lng:.5f}" for lat, lng in points)
    query = (
        f"[out:json][timeout:{max(5, int(math.ceil(timeout)))}];"
        f'node["highway"~"^(stop|traffic_signals)$"](around:{TRAFFIC_CONTROL_AROUND_M},{coords_arg});'
        "out body;"
    )
    headers = {"User-Agent": settings.USER_AGENT}
    async with httpx.AsyncClient(timeout=timeout, headers=headers) as client:
        for url in settings.OVERPASS_URLS:
            try:
                resp = await client.post(url, data={"data": query})
                resp.raise_for_status()
                data = resp.json()
                elems = data.get("elements")
                if isinstance(elems, list):
                    return elems
            except Exception as exc:
                logger.debug("Overpass traffic controls mirror failed (%s): %s", url, exc)
    return []


async def fetch_traffic_controls_for_legs(
    legs_coords: list[list[list[float]]],
    timeout: float = 10.0,
) -> list[list[dict[str, Any]]]:
    """Fetch, filter, and dedupe stop signs and traffic lights for each decoded Valhalla leg."""
    if not legs_coords:
        return []

    sem = asyncio.Semaphore(2)

    async def _process_leg(leg_coords: list[list[float]]) -> list[dict[str, Any]]:
        if len(leg_coords) < 2:
            return []
        sampled = _sample_polyline_points(leg_coords)
        chunks = _chunk_sampled_points(sampled)
        elements: list[dict[str, Any]] = []
        async with sem:
            for chunk in chunks:
                chunk_elems = await _query_overpass_traffic_controls(chunk, timeout=timeout)
                if chunk_elems:
                    elements.extend(chunk_elems)
        return filter_and_dedupe_traffic_controls(elements, leg_coords)

    results = await asyncio.gather(
        *[_process_leg(lc) for lc in legs_coords],
        return_exceptions=True,
    )
    out: list[list[dict[str, Any]]] = []
    for res in results:
        if isinstance(res, list):
            out.append(res)
        else:
            logger.debug("Traffic control fetch failed for leg: %s", res)
            out.append([])
    return out
