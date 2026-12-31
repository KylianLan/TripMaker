from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Any

import httpx

from app.core.config import settings
from app.services.geo_utils import compute_bbox, decode_polyline6, extract_polygon_rings

logger = logging.getLogger(__name__)

VALHALLA_COSTING_MAP = {
    "car": "auto",
    "motorcycle": "motorcycle",
    "bike": "bicycle",
}


class ValhallaError(Exception):
    def __init__(
        self,
        message: str,
        *,
        status_code: int = 503,
        is_exclude_polygon_error: bool = False,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.is_exclude_polygon_error = is_exclude_polygon_error


@dataclass
class ValhallaRouteResult:
    raw_response: dict[str, Any]
    route_geojson: dict[str, Any]
    bbox: list[float] | None
    total_distance_meters: int
    total_duration_seconds: int
    leg_distances_meters: list[int]
    leg_durations_seconds: list[int]


def _is_polygon_error(text: str) -> bool:
    lower = text.lower()
    keywords = ("exclude_polygon", "perimeter", "polygon", "ring")
    return any(k in lower for k in keywords)


def _compact_trace_edges(edges: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Compact Valhalla trace_attributes edges and merge adjacent identical records."""
    compacted: list[dict[str, Any]] = []
    for edge in edges:
        if not isinstance(edge, dict):
            continue
        b = edge.get("begin_shape_index")
        e = edge.get("end_shape_index")
        if b is None or e is None:
            continue
        sl = edge.get("speed_limit")
        sp = edge.get("speed")
        lc = edge.get("lane_count")
        tl = edge.get("turn_lanes")

        sl_val = int(round(float(sl))) if isinstance(sl, (int, float)) and sl > 0 else None
        sp_val = int(round(float(sp))) if isinstance(sp, (int, float)) and sp > 0 else None
        lc_val = int(lc) if isinstance(lc, (int, float)) and lc > 0 else None
        tl_val = tl if isinstance(tl, list) and len(tl) > 0 else None

        if (
            compacted
            and compacted[-1]["sl"] == sl_val
            and compacted[-1]["sp"] == sp_val
            and compacted[-1]["lc"] == lc_val
            and compacted[-1]["tl"] == tl_val
            and int(b) <= compacted[-1]["e"]
        ):
            compacted[-1]["e"] = max(compacted[-1]["e"], int(e))
            continue

        item: dict[str, Any] = {
            "b": int(b),
            "e": int(e),
            "sl": sl_val,
            "sp": sp_val,
            "lc": lc_val,
            "tl": tl_val,
        }
        compacted.append(item)
    return compacted


async def _fetch_leg_trace_attributes(
    client: httpx.AsyncClient,
    shape: str,
    costing: str,
) -> list[dict[str, Any]]:
    """Best-effort fetch of per-edge speed_limit, speed, lane_count and turn_lanes."""
    if not shape:
        return []
    url = f"{settings.VALHALLA_URL.rstrip('/')}/trace_attributes"
    body: dict[str, Any] = {
        "encoded_polyline": shape,
        "shape_match": "walk_or_snap",
        "costing": costing,
        "filters": {
            "attributes": [
                "edge.speed_limit",
                "edge.speed",
                "edge.lane_count",
                "edge.turn_lanes",
                "edge.begin_shape_index",
                "edge.end_shape_index",
            ],
            "action": "include",
        },
    }
    try:
        resp = await client.post(url, json=body, timeout=12.0)
        if resp.status_code >= 400:
            return []
        payload = resp.json()
        edges = payload.get("edges") if isinstance(payload, dict) else None
        if not isinstance(edges, list):
            return []
        return _compact_trace_edges(edges)
    except Exception as exc:
        logger.debug("Valhalla trace_attributes skipped: %s", exc)
        return []


def parse_valhalla_response(data: dict[str, Any]) -> ValhallaRouteResult:
    trip = data.get("trip") or {}
    legs = trip.get("legs") or []
    all_coords: list[list[float]] = []
    leg_distances: list[int] = []
    leg_durations: list[int] = []

    for leg in legs:
        summary = leg.get("summary") or {}
        # Valhalla returns length in kilometers when units="kilometers"
        dist_km = float(summary.get("length") or 0.0)
        dur_sec = float(summary.get("time") or 0.0)
        leg_distances.append(int(round(dist_km * 1000.0)))
        leg_durations.append(int(round(dur_sec)))

        shape_str = leg.get("shape")
        if isinstance(shape_str, str) and shape_str:
            leg_coords = decode_polyline6(shape_str)
            if all_coords and leg_coords and all_coords[-1] == leg_coords[0]:
                all_coords.extend(leg_coords[1:])
            else:
                all_coords.extend(leg_coords)

    trip_summary = trip.get("summary") or {}
    total_distance = int(round(float(trip_summary.get("length") or 0.0) * 1000.0))
    total_duration = int(round(float(trip_summary.get("time") or 0.0)))
    if total_distance == 0 and leg_distances:
        total_distance = sum(leg_distances)
    if total_duration == 0 and leg_durations:
        total_duration = sum(leg_durations)

    route_geojson: dict[str, Any] = {
        "type": "LineString",
        "coordinates": all_coords,
    }
    bbox = compute_bbox(all_coords)

    return ValhallaRouteResult(
        raw_response=data,
        route_geojson=route_geojson,
        bbox=bbox,
        total_distance_meters=total_distance,
        total_duration_seconds=total_duration,
        leg_distances_meters=leg_distances,
        leg_durations_seconds=leg_durations,
    )


async def compute_route(
    waypoints: list[tuple[float, float]],
    transport_mode: str,
    avoid_polygons: list[dict[str, Any]] | None = None,
    shaping_points: dict[int, list[tuple[float, float]]] | None = None,
    themes: list[str] | None = None,
    avoid_highways: bool = False,
    avoid_tolls: bool = False,
) -> ValhallaRouteResult:
    """Call Valhalla /route for ordered (lat, lng) waypoints with optional through shaping points."""
    if len(waypoints) < 2:
        raise ValhallaError("Au moins 2 points (départ et arrivée) sont requis pour calculer un itinéraire.", status_code=422)

    costing = VALHALLA_COSTING_MAP.get(transport_mode, "auto")
    locations: list[dict[str, Any]] = []
    for idx, (lat, lng) in enumerate(waypoints):
        locations.append({"lat": float(lat), "lon": float(lng), "type": "break"})
        if shaping_points and idx in shaping_points and idx < len(waypoints) - 1:
            for slat, slng in shaping_points[idx]:
                locations.append(
                    {
                        "lat": float(slat),
                        "lon": float(slng),
                        "type": "through",
                        "radius": 2000,
                    }
                )

    body: dict[str, Any] = {
        "locations": locations,
        "costing": costing,
        "directions_options": {
            "language": "fr-FR",
            "units": "kilometers",
        },
    }

    rings = extract_polygon_rings(avoid_polygons or [])
    if rings:
        body["exclude_polygons"] = rings

    costing_opts: dict[str, Any] = {}
    if themes:
        scenic = any(t in ("forest", "countryside", "villages", "mountains") for t in themes)
        if scenic and "big_cities" not in themes:
            if costing == "auto":
                costing_opts["use_highways"] = 0.25
            elif costing == "motorcycle":
                costing_opts["use_highways"] = 0.2
                costing_opts["use_trails"] = 0.1
        if costing == "bicycle" and "mountains" in themes:
            costing_opts["use_hills"] = 0.8

    if costing in ("auto", "motorcycle"):
        if avoid_highways:
            costing_opts["use_highways"] = 0.0
        if avoid_tolls:
            costing_opts["use_tolls"] = 0.0

    if costing_opts:
        body["costing_options"] = {costing: costing_opts}

    url = f"{settings.VALHALLA_URL.rstrip('/')}/route"
    headers = {"User-Agent": settings.USER_AGENT}

    try:
        async with httpx.AsyncClient(timeout=45.0, headers=headers) as client:
            resp = await client.post(url, json=body)
    except httpx.RequestError as exc:
        raise ValhallaError(f"Service de routage Valhalla indisponible : {exc}", status_code=503) from exc

    if resp.status_code >= 400:
        err_text = resp.text
        try:
            err_json = resp.json()
            err_text = err_json.get("error") or err_text
        except Exception:
            pass
        if _is_polygon_error(err_text):
            raise ValhallaError(
                "La zone à éviter est invalide ou trop grande pour Valhalla (périmètre excessif). "
                "Veuillez la réduire ou la diviser en plusieurs petites zones.",
                status_code=422,
                is_exclude_polygon_error=True,
            )
        raise ValhallaError(
            f"Erreur Valhalla ({resp.status_code}) : {err_text}",
            status_code=502 if resp.status_code >= 500 else 422,
        )

    data = resp.json()
    legs = (data.get("trip") or {}).get("legs") or []
    if legs:
        try:
            async with httpx.AsyncClient(timeout=12.0, headers=headers) as trace_client:
                attrs_results = await asyncio.gather(
                    *[
                        _fetch_leg_trace_attributes(
                            trace_client,
                            leg.get("shape") if isinstance(leg.get("shape"), str) else "",
                            costing,
                        )
                        for leg in legs
                    ],
                    return_exceptions=True,
                )
            for leg, result in zip(legs, attrs_results):
                if isinstance(result, list) and result:
                    leg["tm_edge_attrs"] = result
        except Exception as exc:
            logger.debug("Valhalla trace_attributes batch failed: %s", exc)

    return parse_valhalla_response(data)
