from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import app.core.database as db_module
from app.core.security import ensure_utc, utc_now
from app.models.generation_job import TripGenerationJob
from app.models.poi import POI
from app.models.trip import Trip
from app.models.trip_avoid_zone import TripAvoidZone
from app.models.trip_stop import TripStop
from app.models.user import User
from app.services.geo_utils import (
    LOOP_THRESHOLD_M,
    analyze_non_expressway_overlap,
    angular_span_degrees,
    bearing_degrees,
    compute_search_area,
    haversine_meters,
    normalize_and_validate_polygon,
    offset_point_meters,
    optimize_stop_order,
    order_loop_stops,
    point_in_any_polygon,
    resolve_max_passengers,
)
from app.services.ollama_service import resolve_llm_config, select_trip_stops
from app.services.overpass_service import fetch_candidate_pois
from app.services.valhalla_service import ValhallaError, ValhallaRouteResult, compute_route
from app.services.wikipedia_service import enrich_pois_parallel

logger = logging.getLogger(__name__)

PROGRESS_MAP: dict[str, int] = {
    "queued": 5,
    "fetching_pois": 25,
    "llm_selecting": 55,
    "routing": 85,
    "completed": 100,
    "failed": 100,
}

STATUS_MESSAGES: dict[str, str] = {
    "queued": "Demande en file d'attente...",
    "fetching_pois": "Collecte des points d'intérêt hors zones évitées...",
    "llm_selecting": "Sélection de l'itinéraire par l'IA locale...",
    "routing": "Calcul du tracé Valhalla et génération des liens GPS...",
    "completed": "Voyage généré avec succès !",
    "failed": "La génération du voyage a échoué.",
}


async def _job_exists(db: AsyncSession, job_id: str) -> bool:
    row_id = (
        await db.execute(select(TripGenerationJob.id).where(TripGenerationJob.id == job_id))
    ).scalar_one_or_none()
    return row_id is not None


async def _set_job_status(
    db: AsyncSession,
    job: TripGenerationJob,
    status: str,
    *,
    trip_id: int | None = None,
    error_message: str | None = None,
) -> bool:
    if not await _job_exists(db, job.id):
        logger.info("TripGenerationJob %s was cancelled/deleted; aborting update to %s", job.id, status)
        await db.rollback()
        return False
    job.status = status
    if status == "fetching_pois" and job.started_at is None:
        job.started_at = utc_now()
    if trip_id is not None:
        job.trip_id = trip_id
    if error_message is not None:
        job.error_message = error_message
    if status in ("completed", "failed"):
        job.completed_at = utc_now()
    await db.commit()
    return True


def _most_excentric_index(
    start: tuple[float, float],
    stops: list[dict[str, Any]],
    end: tuple[float, float],
) -> int:
    """Return index of stop whose removal saves the most haversine detour distance."""
    best_idx = 0
    best_saving = -1.0
    for i in range(len(stops)):
        prev_pt = start if i == 0 else (float(stops[i - 1]["latitude"]), float(stops[i - 1]["longitude"]))
        cur_pt = (float(stops[i]["latitude"]), float(stops[i]["longitude"]))
        next_pt = end if i == len(stops) - 1 else (float(stops[i + 1]["latitude"]), float(stops[i + 1]["longitude"]))
        detour = (
            haversine_meters(prev_pt[0], prev_pt[1], cur_pt[0], cur_pt[1])
            + haversine_meters(cur_pt[0], cur_pt[1], next_pt[0], next_pt[1])
            - haversine_meters(prev_pt[0], prev_pt[1], next_pt[0], next_pt[1])
        )
        if detour > best_saving:
            best_saving = detour
            best_idx = i
    return best_idx


def _choose_stop_to_drop(
    start: tuple[float, float],
    stops: list[dict[str, Any]],
    end: tuple[float, float],
    is_loop: bool,
) -> int:
    if not is_loop or len(stops) < 3:
        return _most_excentric_index(start, stops, end)

    best_idx: int | None = None
    best_saving = -1.0
    for i in range(len(stops)):
        remaining = [(float(s["latitude"]), float(s["longitude"])) for j, s in enumerate(stops) if j != i]
        if angular_span_degrees(start, remaining) < 60.0:
            continue
        prev_pt = start if i == 0 else (float(stops[i - 1]["latitude"]), float(stops[i - 1]["longitude"]))
        cur_pt = (float(stops[i]["latitude"]), float(stops[i]["longitude"]))
        next_pt = end if i == len(stops) - 1 else (float(stops[i + 1]["latitude"]), float(stops[i + 1]["longitude"]))
        detour = (
            haversine_meters(prev_pt[0], prev_pt[1], cur_pt[0], cur_pt[1])
            + haversine_meters(cur_pt[0], cur_pt[1], next_pt[0], next_pt[1])
            - haversine_meters(prev_pt[0], prev_pt[1], next_pt[0], next_pt[1])
        )
        if detour > best_saving:
            best_saving = detour
            best_idx = i

    if best_idx is not None:
        return best_idx
    return _most_excentric_index(start, stops, end)


async def _refine_loop_anti_overlap(
    waypoints: list[tuple[float, float]],
    transport_mode: str,
    avoid_polygons: list[dict[str, Any]],
    initial_route: ValhallaRouteResult,
    max_distance_meters: int | None,
    max_duration_seconds: int | None,
    total_stop_seconds: int,
    themes: list[str] | None = None,
    avoid_highways: bool = False,
    avoid_tolls: bool = False,
) -> ValhallaRouteResult:
    """If a loop retraces non-expressway roads, try lateral shaping points on the worst leg."""
    analysis = analyze_non_expressway_overlap(initial_route.raw_response, waypoints)
    if analysis.overlap_meters <= 1500.0 or analysis.worst_leg_index is None:
        return initial_route

    t_idx = analysis.worst_leg_index
    if t_idx >= len(waypoints) - 1:
        return initial_route

    a = waypoints[t_idx]
    b = waypoints[t_idx + 1]
    mid = ((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0)
    chord_m = haversine_meters(a[0], a[1], b[0], b[1])
    brg = bearing_degrees(a[0], a[1], b[0], b[1])
    offset_m = max(2500.0, min(14000.0, chord_m * 0.30))

    p_left = offset_point_meters(mid[0], mid[1], (brg - 90.0) % 360.0, offset_m)
    p_right = offset_point_meters(mid[0], mid[1], (brg + 90.0) % 360.0, offset_m)

    ref = analysis.overlap_midpoint
    if ref is None:
        others = [waypoints[i] for i in range(len(waypoints)) if i not in (t_idx, t_idx + 1)]
        if others:
            ref = (sum(p[0] for p in others) / len(others), sum(p[1] for p in others) / len(others))

    candidates = [p_left, p_right]
    if ref is not None:
        candidates.sort(
            key=lambda p: haversine_meters(p[0], p[1], ref[0], ref[1]),
            reverse=True,
        )

    dist_cap = (
        max(initial_route.total_distance_meters * 1.30, max_distance_meters * 1.15)
        if max_distance_meters is not None
        else initial_route.total_distance_meters * 1.30
    )
    initial_total_dur = initial_route.total_duration_seconds + total_stop_seconds
    dur_cap = (
        max(initial_total_dur * 1.30, max_duration_seconds * 1.15)
        if max_duration_seconds is not None
        else initial_total_dur * 1.30
    )

    best_route = initial_route
    best_overlap = analysis.overlap_meters

    for cand in candidates:
        if avoid_polygons and point_in_any_polygon(cand[0], cand[1], avoid_polygons):
            continue
        try:
            route_kwargs: dict[str, Any] = {"shaping_points": {t_idx: [cand]}}
            if themes:
                route_kwargs["themes"] = themes
            if avoid_highways:
                route_kwargs["avoid_highways"] = True
            if avoid_tolls:
                route_kwargs["avoid_tolls"] = True
            trial = await compute_route(waypoints, transport_mode, avoid_polygons, **route_kwargs)
        except ValhallaError as exc:
            logger.debug("Loop shaping candidate failed: %s", exc.message)
            continue

        trial_total_dur = trial.total_duration_seconds + total_stop_seconds
        if trial.total_distance_meters > dist_cap or trial_total_dur > dur_cap:
            continue

        trial_analysis = analyze_non_expressway_overlap(trial.raw_response, waypoints)
        improvement = analysis.overlap_meters - trial_analysis.overlap_meters
        min_needed = min(800.0, analysis.overlap_meters * 0.25)
        if trial_analysis.overlap_meters < best_overlap and improvement >= min_needed:
            best_route = trial
            best_overlap = trial_analysis.overlap_meters

    if best_route is not initial_route:
        logger.info(
            "Loop anti-overlap shaping applied on leg %d: overlap %.0fm -> %.0fm, dist %.0fm -> %.0fm",
            t_idx,
            analysis.overlap_meters,
            best_overlap,
            initial_route.total_distance_meters,
            best_route.total_distance_meters,
        )
    return best_route


async def reroute_trip_in_db(
    db: AsyncSession,
    trip: Trip,
    *,
    commit: bool = True,
) -> ValhallaRouteResult:
    """Recompute Valhalla route for an existing trip's stops and avoid zones, updating DB fields."""
    stops = sorted(trip.stops, key=lambda s: s.position)
    waypoints: list[tuple[float, float]] = [(float(trip.start_lat), float(trip.start_lng))]
    for stop in stops:
        waypoints.append((float(stop.latitude), float(stop.longitude)))
    waypoints.append((float(trip.end_lat), float(trip.end_lng)))

    avoid_polygons = [z.polygon_geojson for z in trip.avoid_zones]
    trip_themes = list(trip.themes_json or [])
    avoid_highways = bool(trip.avoid_highways) if trip.transport_mode != "bike" else False
    avoid_tolls = bool(trip.avoid_tolls) if trip.transport_mode != "bike" else False
    route_kwargs: dict[str, Any] = {}
    if trip_themes:
        route_kwargs["themes"] = trip_themes
    if avoid_highways:
        route_kwargs["avoid_highways"] = True
    if avoid_tolls:
        route_kwargs["avoid_tolls"] = True
    route = await compute_route(waypoints, trip.transport_mode, avoid_polygons, **route_kwargs)

    is_loop = haversine_meters(waypoints[0][0], waypoints[0][1], waypoints[-1][0], waypoints[-1][1]) < LOOP_THRESHOLD_M
    if is_loop:
        total_stop_seconds = sum(int(s.suggested_duration_minutes) * 60 for s in stops)
        route = await _refine_loop_anti_overlap(
            waypoints=waypoints,
            transport_mode=trip.transport_mode,
            avoid_polygons=avoid_polygons,
            initial_route=route,
            max_distance_meters=trip.max_distance_meters,
            max_duration_seconds=trip.max_duration_seconds,
            total_stop_seconds=total_stop_seconds,
            themes=trip_themes or None,
            avoid_highways=avoid_highways,
            avoid_tolls=avoid_tolls,
        )

    trip.total_distance_meters = route.total_distance_meters
    trip.total_duration_seconds = route.total_duration_seconds
    trip.bbox_json = route.bbox
    trip.route_geojson = json.dumps(route.route_geojson)
    trip.valhalla_response = json.dumps(route.raw_response)
    trip.updated_at = utc_now()

    for idx, stop in enumerate(stops):
        stop.distance_from_prev_meters = route.leg_distances_meters[idx] if idx < len(route.leg_distances_meters) else 0
        stop.duration_from_prev_seconds = route.leg_durations_seconds[idx] if idx < len(route.leg_durations_seconds) else 0

    if commit:
        await db.commit()
    return route


async def run_trip_generation(job_id: str) -> None:
    """Background 5-step hybrid trip generation pipeline."""
    async with db_module.SessionLocal() as db:
        job = (await db.execute(select(TripGenerationJob).where(TripGenerationJob.id == job_id))).scalar_one_or_none()
        if job is None:
            logger.error("TripGenerationJob %s not found", job_id)
            return

        payload = job.request_payload or {}
        try:
            user = (await db.execute(select(User).where(User.id == job.user_id))).scalar_one()

            transport_mode: str = payload["transport_mode"]
            car_capacity = payload.get("car_capacity") or user.default_car_capacity
            max_passengers = resolve_max_passengers(transport_mode, int(car_capacity))

            start_info = payload["start"]
            end_info = payload["end"]
            start_lat = float(start_info["latitude"])
            start_lng = float(start_info["longitude"])
            end_lat = float(end_info["latitude"])
            end_lng = float(end_info["longitude"])
            raw_dist = payload.get("max_distance_km")
            max_distance_km: float | None = float(raw_dist) if raw_dist is not None else None
            raw_dur = payload.get("max_duration_minutes")
            max_duration_minutes: int | None = int(raw_dur) if raw_dur is not None else None
            max_distance_meters: int | None = (
                int(round(max_distance_km * 1000.0)) if max_distance_km is not None else None
            )
            max_duration_seconds: int | None = max_duration_minutes * 60 if max_duration_minutes is not None else None

            departure_raw = payload.get("departure_at")
            if isinstance(departure_raw, str) and departure_raw:
                departure_at = ensure_utc(datetime.fromisoformat(departure_raw.replace("Z", "+00:00"))) or utc_now()
            else:
                departure_at = utc_now()

            raw_zones = payload.get("avoid_zones") or []
            normalized_zones: list[dict[str, Any]] = []
            for z in raw_zones:
                norm_poly = normalize_and_validate_polygon(z["polygon_geojson"])
                normalized_zones.append(
                    {
                        "label": z.get("label"),
                        "reason_category": z.get("reason_category") or "other",
                        "reason_details": z.get("reason_details"),
                        "polygon_geojson": norm_poly,
                    }
                )
            avoid_polygons = [z["polygon_geojson"] for z in normalized_zones]

            themes = list(payload.get("themes") or [])
            avoid_highways = bool(payload.get("avoid_highways", False)) if transport_mode != "bike" else False
            avoid_tolls = bool(payload.get("avoid_tolls", False)) if transport_mode != "bike" else False
            raw_custom_stops = payload.get("custom_stops") or []
            custom_stops: list[dict[str, Any]] = []
            for cs in raw_custom_stops:
                if isinstance(cs, dict) and cs.get("latitude") is not None and cs.get("longitude") is not None:
                    custom_stops.append(
                        {
                            "label": str(cs.get("label") or "Étape personnalisée").strip()[:255],
                            "latitude": float(cs["latitude"]),
                            "longitude": float(cs["longitude"]),
                        }
                    )
            # Step 1 & 2: Compute search area + fetch POIs (Overpass + cache + shapely filter)
            if not await _set_job_status(db, job, "fetching_pois"):
                return
            area = compute_search_area(
                start_lat, start_lng, end_lat, end_lng, max_distance_km, max_duration_minutes, transport_mode
            )
            poi_kwargs: dict[str, Any] = {}
            if themes:
                poi_kwargs["themes"] = themes
            poi_models = await fetch_candidate_pois(
                db=db,
                area=area,
                transport_mode=transport_mode,
                avoid_polygons=avoid_polygons,
                max_candidates=30,
                **poi_kwargs,
            )
            if not poi_models:
                raise ValueError(
                    "Aucun point d'intérêt trouvé dans la zone sélectionnée. "
                    "Essayez d'augmenter la distance maximale ou de réduire les zones à éviter."
                )

            candidates = [
                {
                    "id": p.id,
                    "name": p.name,
                    "category": p.category,
                    "latitude": float(p.latitude),
                    "longitude": float(p.longitude),
                    "osm_tags": p.osm_tags,
                    "short_description": p.short_description,
                    "wikipedia_url": p.wikipedia_url,
                    "image_url": p.image_url,
                }
                for p in poi_models
            ]

            # Step 3: Local LLM selection (protected by gpu_semaphore, heuristic fallback)
            if not await _set_job_status(db, job, "llm_selecting"):
                return
            llm_kwargs: dict[str, Any] = {"llm_config": resolve_llm_config(user)}
            if themes:
                llm_kwargs["themes"] = themes
            if custom_stops:
                llm_kwargs["custom_stops"] = custom_stops
            selection = await select_trip_stops(
                candidates=candidates,
                start=(start_lat, start_lng),
                end=(end_lat, end_lng),
                start_label=start_info["label"],
                end_label=end_info["label"],
                transport_mode=transport_mode,
                max_distance_km=max_distance_km,
                max_duration_minutes=max_duration_minutes,
                **llm_kwargs,
            )

            by_id = {int(c["id"]): c for c in candidates}
            selected_stops: list[dict[str, Any]] = []
            for choice in selection.stops:
                poi_dict = dict(by_id[choice.poi_id])
                poi_dict["ai_story"] = choice.ai_story
                poi_dict["suggested_duration_minutes"] = choice.suggested_duration_minutes
                selected_stops.append(poi_dict)

            # Step 4: Parallel Wikipedia/Wikimedia enrichment
            await enrich_pois_parallel(selected_stops)

            # Persist enrichment metadata back to POI cache table
            for stop_d in selected_stops:
                poi_row = (await db.execute(select(POI).where(POI.id == stop_d["id"]))).scalar_one_or_none()
                if poi_row is not None:
                    if stop_d.get("short_description") and not poi_row.short_description:
                        poi_row.short_description = stop_d["short_description"]
                    if stop_d.get("wikipedia_url") and not poi_row.wikipedia_url:
                        poi_row.wikipedia_url = stop_d["wikipedia_url"]
                    if stop_d.get("image_url") and not poi_row.image_url:
                        poi_row.image_url = stop_d["image_url"]

            # Merge manual user waypoints (deduplicating LLM stops within 250m of a custom stop)
            if custom_stops:
                filtered_stops: list[dict[str, Any]] = []
                for s in selected_stops:
                    slat, slng = float(s["latitude"]), float(s["longitude"])
                    if any(haversine_meters(slat, slng, cs["latitude"], cs["longitude"]) < 250.0 for cs in custom_stops):
                        continue
                    filtered_stops.append(s)
                for cs in custom_stops:
                    filtered_stops.append(
                        {
                            "id": None,
                            "name": cs["label"],
                            "category": "custom",
                            "latitude": cs["latitude"],
                            "longitude": cs["longitude"],
                            "ai_story": "Étape ajoutée manuellement.",
                            "suggested_duration_minutes": 30 if transport_mode != "bike" else 20,
                            "is_custom": True,
                        }
                    )
                pts = [(float(s["latitude"]), float(s["longitude"])) for s in filtered_stops]
                if len(pts) >= 2:
                    if area.is_loop:
                        order = order_loop_stops((start_lat, start_lng), pts)
                    else:
                        order = optimize_stop_order((start_lat, start_lng), pts, (end_lat, end_lng))
                    selected_stops = [filtered_stops[i] for i in order]
                else:
                    selected_stops = filtered_stops

            # Step 5: Valhalla routing + constraint reduction pass
            if not await _set_job_status(db, job, "routing"):
                return
            start_pt = (start_lat, start_lng)
            end_pt = (end_lat, end_lng)

            route: ValhallaRouteResult | None = None
            route_kwargs: dict[str, Any] = {}
            if themes:
                route_kwargs["themes"] = themes
            if avoid_highways:
                route_kwargs["avoid_highways"] = True
            if avoid_tolls:
                route_kwargs["avoid_tolls"] = True
            while True:
                waypoints = [start_pt] + [(float(s["latitude"]), float(s["longitude"])) for s in selected_stops] + [end_pt]
                route = await compute_route(waypoints, transport_mode, avoid_polygons, **route_kwargs)
                total_stop_seconds = sum(int(s["suggested_duration_minutes"]) * 60 for s in selected_stops)
                over_dist = max_distance_meters is not None and route.total_distance_meters > max_distance_meters
                over_dur = (
                    max_duration_seconds is not None
                    and (route.total_duration_seconds + total_stop_seconds) > max_duration_seconds
                )
                if (over_dist or over_dur) and len(selected_stops) > 1:
                    if area.is_loop and len(selected_stops) == 2:
                        severely_over_dist = (
                            max_distance_meters is not None
                            and route.total_distance_meters > max_distance_meters * 1.25
                        )
                        severely_over_dur = (
                            max_duration_seconds is not None
                            and (route.total_duration_seconds + total_stop_seconds) > max_duration_seconds * 1.25
                        )
                        if not (severely_over_dist or severely_over_dur):
                            break
                    non_custom_indices = [idx for idx, s in enumerate(selected_stops) if not s.get("is_custom")]
                    if not non_custom_indices:
                        break
                    if len(non_custom_indices) == len(selected_stops):
                        drop_idx = _choose_stop_to_drop(start_pt, selected_stops, end_pt, area.is_loop)
                    else:
                        non_custom_stops = [selected_stops[idx] for idx in non_custom_indices]
                        rel_drop = _most_excentric_index(start_pt, non_custom_stops, end_pt)
                        drop_idx = non_custom_indices[rel_drop]
                    logger.info(
                        "Dropping stop '%s' to meet bounds (dist=%dm/%s, dur=%ds/%s)",
                        selected_stops[drop_idx]["name"],
                        route.total_distance_meters,
                        f"{max_distance_meters}m" if max_distance_meters is not None else "none",
                        route.total_duration_seconds + total_stop_seconds,
                        str(max_duration_seconds) if max_duration_seconds is not None else "none",
                    )
                    selected_stops.pop(drop_idx)
                    continue
                break

            assert route is not None
            if not await _job_exists(db, job_id):
                logger.info("TripGenerationJob %s was cancelled/deleted before trip creation; aborting.", job_id)
                await db.rollback()
                return
            total_stop_seconds = sum(int(s["suggested_duration_minutes"]) * 60 for s in selected_stops)
            if area.is_loop:
                final_waypoints = (
                    [start_pt] + [(float(s["latitude"]), float(s["longitude"])) for s in selected_stops] + [end_pt]
                )
                route = await _refine_loop_anti_overlap(
                    waypoints=final_waypoints,
                    transport_mode=transport_mode,
                    avoid_polygons=avoid_polygons,
                    initial_route=route,
                    max_distance_meters=max_distance_meters,
                    max_duration_seconds=max_duration_seconds,
                    total_stop_seconds=total_stop_seconds,
                    themes=themes or None,
                    avoid_highways=avoid_highways,
                    avoid_tolls=avoid_tolls,
                )
            scheduled_end_at = departure_at + timedelta(seconds=route.total_duration_seconds + total_stop_seconds)

            trip = Trip(
                creator_id=user.id,
                title=selection.title,
                summary=selection.summary,
                transport_mode=transport_mode,
                themes_json=themes or None,
                avoid_highways=avoid_highways,
                avoid_tolls=avoid_tolls,
                max_passengers=max_passengers,
                start_label=start_info["label"],
                start_lat=Decimal(f"{start_lat:.7f}"),
                start_lng=Decimal(f"{start_lng:.7f}"),
                end_label=end_info["label"],
                end_lat=Decimal(f"{end_lat:.7f}"),
                end_lng=Decimal(f"{end_lng:.7f}"),
                max_distance_meters=(
                    max_distance_meters if max_distance_meters is not None else max(route.total_distance_meters, 1000)
                ),
                max_duration_seconds=max_duration_seconds,
                total_distance_meters=route.total_distance_meters,
                total_duration_seconds=route.total_duration_seconds,
                bbox_json=route.bbox,
                route_geojson=json.dumps(route.route_geojson),
                valhalla_response=json.dumps(route.raw_response),
                status="planned",
                scheduled_end_at=scheduled_end_at,
                llm_model_used=selection.model_used,
            )
            db.add(trip)
            await db.flush()

            for pos, stop_d in enumerate(selected_stops, start=1):
                leg_idx = pos - 1
                db.add(
                    TripStop(
                        trip_id=trip.id,
                        poi_id=int(stop_d["id"]) if stop_d.get("id") is not None else None,
                        position=pos,
                        name=stop_d["name"],
                        category=stop_d["category"],
                        latitude=Decimal(f"{float(stop_d['latitude']):.7f}"),
                        longitude=Decimal(f"{float(stop_d['longitude']):.7f}"),
                        ai_story=stop_d.get("ai_story"),
                        suggested_duration_minutes=int(stop_d.get("suggested_duration_minutes", 30)),
                        distance_from_prev_meters=(
                            route.leg_distances_meters[leg_idx] if leg_idx < len(route.leg_distances_meters) else 0
                        ),
                        duration_from_prev_seconds=(
                            route.leg_durations_seconds[leg_idx] if leg_idx < len(route.leg_durations_seconds) else 0
                        ),
                        image_url=stop_d.get("image_url"),
                        wikipedia_url=stop_d.get("wikipedia_url"),
                    )
                )

            for z in normalized_zones:
                db.add(
                    TripAvoidZone(
                        trip_id=trip.id,
                        created_by=user.id,
                        label=z.get("label"),
                        reason_category=z["reason_category"],
                        reason_details=z.get("reason_details"),
                        polygon_geojson=z["polygon_geojson"],
                    )
                )

            await _set_job_status(db, job, "completed", trip_id=trip.id)
        except ValhallaError as exc:
            logger.warning("Trip generation job %s failed (Valhalla): %s", job_id, exc.message)
            await db.rollback()
            job = (await db.execute(select(TripGenerationJob).where(TripGenerationJob.id == job_id))).scalar_one_or_none()
            if job:
                await _set_job_status(db, job, "failed", error_message=exc.message)
        except Exception as exc:
            logger.exception("Trip generation job %s failed", job_id)
            await db.rollback()
            job = (await db.execute(select(TripGenerationJob).where(TripGenerationJob.id == job_id))).scalar_one_or_none()
            if job:
                await _set_job_status(db, job, "failed", error_message=str(exc) or "Erreur interne lors de la génération.")
