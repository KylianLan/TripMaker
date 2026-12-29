from __future__ import annotations

import logging
from typing import Any

import httpx

from app.core.config import settings
from app.schemas.geo import GeoPoint

logger = logging.getLogger(__name__)


def _format_photon_label(properties: dict[str, Any]) -> str:
    parts: list[str] = []
    for key in ("name", "city", "county", "state", "country"):
        val = properties.get(key)
        if val and isinstance(val, str) and val not in parts:
            parts.append(val)
    if not parts:
        return "Lieu inconnu"
    return ", ".join(parts[:3])


def _feature_to_geopoint(feature: dict[str, Any]) -> GeoPoint | None:
    geom = feature.get("geometry") or {}
    coords = geom.get("coordinates")
    if not isinstance(coords, list) or len(coords) < 2:
        return None
    lng, lat = float(coords[0]), float(coords[1])
    props = feature.get("properties") or {}
    label = _format_photon_label(props)
    return GeoPoint(label=label, latitude=round(lat, 6), longitude=round(lng, 6))


async def autocomplete(
    query: str,
    lat: float | None = None,
    lng: float | None = None,
    limit: int = 8,
) -> list[GeoPoint]:
    params: dict[str, Any] = {"q": query, "limit": limit, "lang": "fr"}
    if lat is not None and lng is not None:
        params["lat"] = lat
        params["lon"] = lng

    headers = {"User-Agent": settings.USER_AGENT}
    async with httpx.AsyncClient(timeout=15.0, headers=headers) as client:
        resp = await client.get(f"{settings.PHOTON_URL.rstrip('/')}/api", params=params)
        resp.raise_for_status()
        payload = resp.json()

    results: list[GeoPoint] = []
    for feature in payload.get("features") or []:
        pt = _feature_to_geopoint(feature)
        if pt is not None:
            results.append(pt)
    return results


async def reverse_geocode(lat: float, lng: float) -> GeoPoint:
    params: dict[str, Any] = {"lat": lat, "lon": lng, "lang": "fr"}
    headers = {"User-Agent": settings.USER_AGENT}
    async with httpx.AsyncClient(timeout=15.0, headers=headers) as client:
        resp = await client.get(f"{settings.PHOTON_URL.rstrip('/')}/reverse", params=params)
        resp.raise_for_status()
        payload = resp.json()

    features = payload.get("features") or []
    if features:
        pt = _feature_to_geopoint(features[0])
        if pt is not None:
            return pt
    return GeoPoint(
        label=f"{lat:.5f}, {lng:.5f}",
        latitude=round(lat, 6),
        longitude=round(lng, 6),
    )
