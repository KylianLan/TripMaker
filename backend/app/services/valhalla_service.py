from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Any

import httpx

from app.core.config import settings
from app.services.geo_utils import (
    compute_bbox,
    decode_polyline6,
    encode_polyline6,
    extract_polygon_rings,
)
from app.services.overpass_service import (
    fetch_traffic_controls_for_legs,
    merge_traffic_controls,
)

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
) -> tuple[list[dict[str, Any]], list[int]]:
    """Best-effort fetch of per-edge speed/lane attrs and fallback traffic_signal shape indices."""
    if not shape:
        return ([], [])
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
                "node.traffic_signal",
            ],
            "action": "include",
        },
    }
    try:
        resp = await client.post(url, json=body, timeout=12.0)
        if resp.status_code >= 400:
            return ([], [])
        payload = resp.json()
        edges = payload.get("edges") if isinstance(payload, dict) else None
        if not isinstance(edges, list):
            return ([], [])
        fallback_signal_indices: list[int] = []
        for edge in edges:
            if not isinstance(edge, dict):
                continue
            end_node = edge.get("end_node")
            if isinstance(end_node, dict) and end_node.get("traffic_signal") is True:
                end_idx = edge.get("end_shape_index")
                if isinstance(end_idx, (int, float)):
                    fallback_signal_indices.append(int(end_idx))
        return (_compact_trace_edges(edges), fallback_signal_indices)
    except Exception as exc:
        logger.debug("Valhalla trace_attributes skipped: %s", exc)
        return ([], [])


def _fallback_signals_from_indices(
    indices: list[int],
    leg_coords: list[list[float]],
) -> list[dict[str, Any]]:
    if not indices or not leg_coords:
        return []
    out: list[dict[str, Any]] = []
    max_idx = len(leg_coords) - 1
    for raw_idx in indices:
        idx = max(0, min(max_idx, int(raw_idx)))
        lng, lat = leg_coords[idx][0], leg_coords[idx][1]
        out.append({"k": "signal", "lat": round(float(lat), 6), "lng": round(float(lng), 6), "i": idx})
    return out


async def enrich_valhalla_traffic_controls(
    data: dict[str, Any],
    timeout: float = 10.0,
) -> bool:
    """Populate missing leg['tm_traffic_controls'] in a Valhalla response dict (best-effort)."""
    legs = (data.get("trip") or {}).get("legs") or []
    if not isinstance(legs, list) or not legs:
        return False

    missing_indices: list[int] = []
    missing_coords: list[list[list[float]]] = []
    for idx, leg in enumerate(legs):
        if not isinstance(leg, dict) or "tm_traffic_controls" in leg:
            continue
        shape_str = leg.get("shape") if isinstance(leg.get("shape"), str) else ""
        leg_coords = decode_polyline6(shape_str) if shape_str else []
        missing_indices.append(idx)
        missing_coords.append(leg_coords)

    if not missing_indices:
        return False

    controls_list = await fetch_traffic_controls_for_legs(missing_coords, timeout=timeout)
    updated = False
    for leg_idx, controls in zip(missing_indices, controls_list):
        legs[leg_idx]["tm_traffic_controls"] = controls
        updated = True
    return updated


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


def _osrm_modifier_fr(modifier: str) -> str:
    return {
        "sharp right": "franchement à droite",
        "right": "à droite",
        "slight right": "légèrement à droite",
        "sharp left": "franchement à gauche",
        "left": "à gauche",
        "slight left": "légèrement à gauche",
        "straight": "tout droit",
        "uturn": "demi-tour",
    }.get(modifier, "tout droit")


def _osrm_step_to_valhalla_maneuver(
    step: dict[str, Any],
    begin_idx: int,
    end_idx: int,
) -> dict[str, Any]:
    man = step.get("maneuver") or {}
    m_type = str(man.get("type") or "").lower()
    modifier = str(man.get("modifier") or "straight").lower()
    exit_num = man.get("exit")
    raw_name = str(step.get("name") or "").strip()
    street_names = [raw_name] if raw_name else []
    dist_m = float(step.get("distance") or 0.0)
    dur_s = float(step.get("duration") or 0.0)

    is_left = "left" in modifier
    mod_fr = _osrm_modifier_fr(modifier)
    on_street = f" sur {raw_name}" if raw_name else ""

    valhalla_type = 8
    roundabout_exit: int | None = None

    if m_type == "depart":
        valhalla_type = 1
        instruction = f"Prenez la direction{on_street}" if raw_name else "Démarrez l’itinéraire"
    elif m_type == "arrive":
        valhalla_type = 4
        instruction = "Vous êtes arrivé à destination"
    elif m_type in ("roundabout", "rotary"):
        valhalla_type = 26
        if isinstance(exit_num, (int, float)) and exit_num >= 1:
            roundabout_exit = int(exit_num)
            instruction = f"Au rond-point, prenez la {roundabout_exit}e sortie{on_street}"
        else:
            instruction = f"Prenez le rond-point{on_street}"
    elif m_type in ("exit roundabout", "exit rotary"):
        valhalla_type = 27
        instruction = f"Quittez le rond-point{on_street}"
    elif modifier == "uturn":
        valhalla_type = 13 if is_left else 12
        instruction = f"Faites demi-tour{on_street}"
    elif m_type == "on ramp":
        valhalla_type = 19 if is_left else 18
        instruction = f"Prenez la bretelle {mod_fr}{on_street}"
    elif m_type == "off ramp":
        valhalla_type = 21 if is_left else 20
        instruction = f"Prenez la sortie {mod_fr}{on_street}"
    elif m_type == "merge":
        valhalla_type = 22
        instruction = f"Rejoignez la voie{on_street}"
    elif m_type == "fork":
        valhalla_type = 24 if is_left else 23
        instruction = f"À l’embranchement, restez {mod_fr}{on_street}"
    else:
        if modifier == "sharp right":
            valhalla_type = 11
            instruction = f"Tournez franchement à droite{on_street}"
        elif modifier == "right":
            valhalla_type = 10
            instruction = f"Tournez à droite{on_street}"
        elif modifier == "slight right":
            valhalla_type = 9
            instruction = f"Serrez légèrement à droite{on_street}"
        elif modifier == "sharp left":
            valhalla_type = 14
            instruction = f"Tournez franchement à gauche{on_street}"
        elif modifier == "left":
            valhalla_type = 15
            instruction = f"Tournez à gauche{on_street}"
        elif modifier == "slight left":
            valhalla_type = 16
            instruction = f"Serrez légèrement à gauche{on_street}"
        else:
            valhalla_type = 8
            instruction = f"Continuez tout droit{on_street}"

    out: dict[str, Any] = {
        "type": valhalla_type,
        "instruction": instruction,
        "verbal_pre_transition_instruction": instruction,
        "time": round(dur_s, 1),
        "length": round(dist_m / 1000.0, 4),
        "begin_shape_index": begin_idx,
        "end_shape_index": end_idx,
    }
    if street_names:
        out["street_names"] = street_names
    if roundabout_exit is not None:
        out["roundabout_exit_count"] = roundabout_exit
    return out


def _extract_osrm_step_edge_attr(
    step: dict[str, Any],
    begin_idx: int,
    end_idx: int,
) -> dict[str, Any] | None:
    dist_m = float(step.get("distance") or 0.0)
    dur_s = float(step.get("duration") or 0.0)
    sp_val: int | None = None
    if dur_s >= 3.0 and dist_m >= 20.0:
        avg_kmh = (dist_m / dur_s) * 3.6
        if 5.0 <= avg_kmh <= 160.0:
            sp_val = int(round(avg_kmh))

    tl_val: list[dict[str, Any]] | None = None
    lc_val: int | None = None
    intersections = step.get("intersections") or []
    for inter in reversed(intersections):
        if not isinstance(inter, dict):
            continue
        lanes = inter.get("lanes")
        if isinstance(lanes, list) and len(lanes) >= 2:
            lc_val = len(lanes)
            tl_val = [
                {
                    "directions": (
                        lane.get("indications")
                        if isinstance(lane.get("indications"), list) and lane.get("indications")
                        else ["straight"]
                    ),
                    "active": bool(lane.get("valid", False)),
                }
                for lane in lanes
                if isinstance(lane, dict)
            ]
            break

    if sp_val is None and tl_val is None and lc_val is None:
        return None
    return {
        "b": begin_idx,
        "e": end_idx,
        "sl": None,
        "sp": sp_val,
        "lc": lc_val,
        "tl": tl_val,
    }


async def _compute_route_osrm_fallback(
    waypoints: list[tuple[float, float]],
    transport_mode: str,
    shaping_points: dict[int, list[tuple[float, float]]] | None = None,
) -> dict[str, Any]:
    all_pts: list[tuple[float, float]] = []
    break_indices: list[int] = []
    for idx, (lat, lng) in enumerate(waypoints):
        break_indices.append(len(all_pts))
        all_pts.append((float(lat), float(lng)))
        if shaping_points and idx in shaping_points and idx < len(waypoints) - 1:
            for slat, slng in shaping_points[idx]:
                all_pts.append((float(slat), float(slng)))

    coords_str = ";".join(f"{lng:.6f},{lat:.6f}" for lat, lng in all_pts)
    params: dict[str, str] = {
        "overview": "false",
        "steps": "true",
        "geometries": "polyline6",
    }
    if len(break_indices) < len(all_pts):
        params["waypoints"] = ";".join(str(i) for i in break_indices)

    base_urls = (
        [settings.OSRM_BIKE_URL, settings.OSRM_FALLBACK_URL]
        if transport_mode == "bike"
        else [settings.OSRM_CAR_URL, settings.OSRM_FALLBACK_URL]
    )
    headers = {"User-Agent": settings.USER_AGENT}
    last_error: str = ""
    osrm_payload: dict[str, Any] | None = None

    async with httpx.AsyncClient(timeout=httpx.Timeout(25.0, connect=6.0), headers=headers) as client:
        for base in base_urls:
            base_clean = base.rstrip("/")
            if not base_clean:
                continue
            url = f"{base_clean}/route/v1/driving/{coords_str}"
            try:
                resp = await client.get(url, params=params)
                if resp.status_code >= 400:
                    last_error = f"HTTP {resp.status_code} ({base_clean})"
                    continue
                parsed = resp.json()
                if isinstance(parsed, dict) and parsed.get("code") == "Ok" and parsed.get("routes"):
                    osrm_payload = parsed
                    logger.info("Routing fallback succeeded via %s", base_clean)
                    break
                last_error = f"{parsed.get('code') or 'invalid'} ({base_clean})"
            except Exception as exc:
                last_error = f"{exc} ({base_clean})"

    if osrm_payload is None:
        raise ValhallaError(
            f"Services de routage Valhalla et OSRM indisponibles : {last_error or 'aucune réponse'}",
            status_code=503,
        )

    route_obj = osrm_payload["routes"][0]
    osrm_legs = route_obj.get("legs") or []
    valhalla_legs: list[dict[str, Any]] = []
    legs_coords: list[list[list[float]]] = []
    total_dist_m = 0.0
    total_dur_s = 0.0

    for oleg in osrm_legs:
        leg_coords: list[list[float]] = []
        maneuvers: list[dict[str, Any]] = []
        edge_attrs: list[dict[str, Any]] = []
        leg_dist_m = float(oleg.get("distance") or 0.0)
        leg_dur_s = float(oleg.get("duration") or 0.0)
        total_dist_m += leg_dist_m
        total_dur_s += leg_dur_s

        for step in oleg.get("steps") or []:
            if not isinstance(step, dict):
                continue
            geom = step.get("geometry")
            step_coords: list[list[float]] = []
            if isinstance(geom, str) and geom:
                try:
                    step_coords = decode_polyline6(geom)
                except ValueError:
                    step_coords = []

            if step_coords:
                if leg_coords and leg_coords[-1] == step_coords[0]:
                    begin_idx = len(leg_coords) - 1
                    leg_coords.extend(step_coords[1:])
                else:
                    begin_idx = len(leg_coords)
                    leg_coords.extend(step_coords)
                end_idx = max(begin_idx, len(leg_coords) - 1)
            else:
                begin_idx = max(0, len(leg_coords) - 1)
                end_idx = begin_idx

            maneuvers.append(_osrm_step_to_valhalla_maneuver(step, begin_idx, end_idx))
            edge = _extract_osrm_step_edge_attr(step, begin_idx, end_idx)
            if edge is not None:
                edge_attrs.append(edge)

        shape_encoded = encode_polyline6(leg_coords) if leg_coords else ""
        leg_dict: dict[str, Any] = {
            "summary": {
                "length": round(leg_dist_m / 1000.0, 4),
                "time": round(leg_dur_s, 1),
            },
            "shape": shape_encoded,
            "maneuvers": maneuvers,
        }
        if edge_attrs:
            leg_dict["tm_edge_attrs"] = edge_attrs
        valhalla_legs.append(leg_dict)
        legs_coords.append(leg_coords)

    if legs_coords:
        try:
            controls_list = await fetch_traffic_controls_for_legs(legs_coords, timeout=8.0)
            for leg_dict, controls in zip(valhalla_legs, controls_list):
                leg_dict["tm_traffic_controls"] = controls
        except Exception as exc:
            logger.debug("OSRM fallback traffic controls enrichment skipped: %s", exc)

    return {
        "trip": {
            "legs": valhalla_legs,
            "summary": {
                "length": round(total_dist_m / 1000.0, 4),
                "time": round(total_dur_s, 1),
            },
            "units": "kilometers",
        }
    }


VALHALLA_FALLBACK_STATUS_CODES = {403, 404, 408, 429}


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
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(35.0, connect=4.5),
            headers=headers,
        ) as client:
            resp = await client.post(url, json=body)
    except httpx.RequestError as exc:
        logger.warning("Valhalla unreachable (%s), switching to OSRM fallback", exc)
        osrm_data = await _compute_route_osrm_fallback(
            waypoints,
            transport_mode,
            shaping_points=shaping_points,
        )
        return parse_valhalla_response(osrm_data)

    if resp.status_code >= 500 or resp.status_code in VALHALLA_FALLBACK_STATUS_CODES:
        logger.warning(
            "Valhalla returned HTTP %s, switching to OSRM fallback",
            resp.status_code,
        )
        osrm_data = await _compute_route_osrm_fallback(
            waypoints,
            transport_mode,
            shaping_points=shaping_points,
        )
        return parse_valhalla_response(osrm_data)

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
        legs_coords: list[list[list[float]]] = [
            decode_polyline6(leg.get("shape"))
            if isinstance(leg.get("shape"), str) and leg.get("shape")
            else []
            for leg in legs
        ]
        try:
            async def _fetch_all_attrs() -> list[tuple[list[dict[str, Any]], list[int]]]:
                async with httpx.AsyncClient(timeout=12.0, headers=headers) as trace_client:
                    results = await asyncio.gather(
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
                normalized: list[tuple[list[dict[str, Any]], list[int]]] = []
                for res in results:
                    if isinstance(res, tuple) and len(res) == 2:
                        normalized.append(res)
                    else:
                        normalized.append(([], []))
                return normalized

            attrs_results, controls_results = await asyncio.gather(
                _fetch_all_attrs(),
                fetch_traffic_controls_for_legs(legs_coords, timeout=10.0),
                return_exceptions=True,
            )

            attrs_list = (
                attrs_results
                if isinstance(attrs_results, list)
                else [([], []) for _ in legs]
            )
            controls_list = (
                controls_results
                if isinstance(controls_results, list)
                else [[] for _ in legs]
            )

            for leg, leg_coords, (edge_attrs, fallback_sig_indices), overpass_controls in zip(
                legs, legs_coords, attrs_list, controls_list
            ):
                if edge_attrs:
                    leg["tm_edge_attrs"] = edge_attrs
                fallback_signals = _fallback_signals_from_indices(fallback_sig_indices, leg_coords)
                leg["tm_traffic_controls"] = merge_traffic_controls(overpass_controls, fallback_signals)
        except Exception as exc:
            logger.debug("Valhalla enrichment batch failed: %s", exc)

    return parse_valhalla_response(data)
