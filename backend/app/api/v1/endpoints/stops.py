from __future__ import annotations

from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_verified_user
from app.api.v1.endpoints.trips import (
    assert_trip_owner,
    load_trip_full,
    serialize_trip_detail,
)
from app.core.security import utc_now
from app.models.user import User
from app.schemas.trip import ReorderStopsRequest, TripDetailResponse
from app.services.geo_utils import compute_search_area
from app.services.ollama_service import pick_alternative_stop, resolve_llm_config
from app.services.overpass_service import fetch_candidate_pois
from app.services.trip_generator import reroute_trip_in_db
from app.services.valhalla_service import ValhallaError
from app.services.wikipedia_service import enrich_pois_parallel

router = APIRouter(prefix="/trips/{trip_id}/stops", tags=["Stops"])


@router.put("/reorder", response_model=TripDetailResponse)
async def reorder_stops(
    trip_id: int,
    payload: ReorderStopsRequest,
    user: User = Depends(get_verified_user),
    db: AsyncSession = Depends(get_db),
) -> TripDetailResponse:
    trip = assert_trip_owner(await load_trip_full(db, trip_id), user.id)
    existing_ids = {s.id for s in trip.stops}
    if len(payload.stop_ids) != len(existing_ids) or set(payload.stop_ids) != existing_ids:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="La liste 'stop_ids' doit contenir exactement toutes les étapes actuelles du voyage.",
        )

    by_id = {s.id: s for s in trip.stops}
    for pos, stop_id in enumerate(payload.stop_ids, start=1):
        by_id[stop_id].position = pos
    trip.stops.sort(key=lambda s: s.position)
    trip.updated_at = utc_now()

    try:
        await reroute_trip_in_db(db, trip, commit=False)
    except ValhallaError as exc:
        await db.rollback()
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    await db.commit()
    refreshed = await load_trip_full(db, trip.id)
    assert refreshed is not None
    return TripDetailResponse(data=serialize_trip_detail(refreshed, user.id))


@router.delete("/{stop_id}", response_model=TripDetailResponse)
async def delete_stop(
    trip_id: int,
    stop_id: int,
    user: User = Depends(get_verified_user),
    db: AsyncSession = Depends(get_db),
) -> TripDetailResponse:
    trip = assert_trip_owner(await load_trip_full(db, trip_id), user.id)
    target = next((s for s in trip.stops if s.id == stop_id), None)
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Étape introuvable.")

    trip.stops.remove(target)
    await db.delete(target)
    await db.flush()

    remaining = sorted(trip.stops, key=lambda s: s.position)
    for pos, stop in enumerate(remaining, start=1):
        stop.position = pos
    trip.updated_at = utc_now()

    try:
        await reroute_trip_in_db(db, trip, commit=False)
    except ValhallaError as exc:
        await db.rollback()
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    await db.commit()
    refreshed = await load_trip_full(db, trip.id)
    assert refreshed is not None
    return TripDetailResponse(data=serialize_trip_detail(refreshed, user.id))


@router.post("/{stop_id}/regenerate", response_model=TripDetailResponse)
async def regenerate_stop(
    trip_id: int,
    stop_id: int,
    user: User = Depends(get_verified_user),
    db: AsyncSession = Depends(get_db),
) -> TripDetailResponse:
    trip = assert_trip_owner(await load_trip_full(db, trip_id), user.id)
    target = next((s for s in trip.stops if s.id == stop_id), None)
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Étape introuvable.")

    used_poi_ids = {s.poi_id for s in trip.stops if s.poi_id is not None}
    area = compute_search_area(
        float(trip.start_lat),
        float(trip.start_lng),
        float(trip.end_lat),
        float(trip.end_lng),
        max(10.0, trip.max_distance_meters / 1000.0),
        max(30, trip.max_duration_seconds // 60) if trip.max_duration_seconds is not None else None,
        trip.transport_mode,
    )
    avoid_polygons = [z.polygon_geojson for z in trip.avoid_zones]

    candidate_models = await fetch_candidate_pois(
        db=db,
        area=area,
        transport_mode=trip.transport_mode,
        avoid_polygons=avoid_polygons,
        exclude_poi_ids=used_poi_ids,
        max_candidates=20,
    )
    if not candidate_models:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Aucun autre point d'intérêt disponible dans cette zone pour remplacer cette étape.",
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
        for p in candidate_models
    ]

    choice, model_used = await pick_alternative_stop(
        candidates,
        target.name,
        trip.transport_mode,
        llm_config=resolve_llm_config(user),
    )
    chosen_dict = dict(next(c for c in candidates if int(c["id"]) == choice.poi_id))
    await enrich_pois_parallel([chosen_dict])

    target.poi_id = int(chosen_dict["id"])
    target.name = chosen_dict["name"]
    target.category = chosen_dict["category"]
    target.latitude = Decimal(f"{float(chosen_dict['latitude']):.7f}")
    target.longitude = Decimal(f"{float(chosen_dict['longitude']):.7f}")
    target.ai_story = choice.ai_story
    target.suggested_duration_minutes = choice.suggested_duration_minutes
    target.image_url = chosen_dict.get("image_url")
    target.wikipedia_url = chosen_dict.get("wikipedia_url")
    trip.llm_model_used = model_used
    trip.updated_at = utc_now()

    try:
        await reroute_trip_in_db(db, trip, commit=False)
    except ValhallaError as exc:
        await db.rollback()
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    await db.commit()
    refreshed = await load_trip_full(db, trip.id)
    assert refreshed is not None
    return TripDetailResponse(data=serialize_trip_detail(refreshed, user.id))
