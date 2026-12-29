from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_verified_user
from app.api.v1.endpoints.trips import (
    assert_trip_avoid_zone_editor,
    load_trip_full,
    serialize_avoid_zone,
    serialize_trip_detail,
)
from app.core.security import utc_now
from app.models.trip_avoid_zone import TripAvoidZone
from app.models.user import User
from app.schemas.avoid_zone import AvoidZoneCreate, AvoidZoneUpdate
from app.schemas.trip import AvoidZoneMutationResponse
from app.services.geo_utils import normalize_and_validate_polygon
from app.services.trip_generator import reroute_trip_in_db
from app.services.valhalla_service import ValhallaError

router = APIRouter(prefix="/trips/{trip_id}/avoid-zones", tags=["Avoid Zones"])


@router.post("", response_model=AvoidZoneMutationResponse, status_code=status.HTTP_201_CREATED)
async def create_avoid_zone(
    trip_id: int,
    payload: AvoidZoneCreate,
    user: User = Depends(get_verified_user),
    db: AsyncSession = Depends(get_db),
) -> AvoidZoneMutationResponse:
    trip = assert_trip_avoid_zone_editor(await load_trip_full(db, trip_id), user.id)
    try:
        normalized_poly = normalize_and_validate_polygon(payload.polygon_geojson)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc

    zone = TripAvoidZone(
        trip_id=trip.id,
        created_by=user.id,
        label=payload.label,
        reason_category=payload.reason_category,
        reason_details=payload.reason_details,
        polygon_geojson=normalized_poly,
    )
    trip.avoid_zones.append(zone)
    db.add(zone)
    await db.flush()

    try:
        await reroute_trip_in_db(db, trip, commit=False)
    except ValhallaError as exc:
        await db.rollback()
        code = status.HTTP_422_UNPROCESSABLE_CONTENT if exc.is_exclude_polygon_error else exc.status_code
        raise HTTPException(status_code=code, detail=exc.message) from exc

    trip.updated_at = utc_now()
    await db.commit()

    refreshed = await load_trip_full(db, trip.id)
    assert refreshed is not None
    saved_zone = next(z for z in refreshed.avoid_zones if z.id == zone.id)
    return AvoidZoneMutationResponse(
        data=serialize_trip_detail(refreshed, user.id),
        avoid_zone=serialize_avoid_zone(saved_zone),
    )


@router.patch("/{zone_id}", response_model=AvoidZoneMutationResponse)
async def update_avoid_zone(
    trip_id: int,
    zone_id: int,
    payload: AvoidZoneUpdate,
    user: User = Depends(get_verified_user),
    db: AsyncSession = Depends(get_db),
) -> AvoidZoneMutationResponse:
    trip = assert_trip_avoid_zone_editor(await load_trip_full(db, trip_id), user.id)
    zone = next((z for z in trip.avoid_zones if z.id == zone_id), None)
    if zone is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Zone à éviter introuvable.")

    if payload.label is not None:
        zone.label = payload.label
    if payload.reason_category is not None:
        zone.reason_category = payload.reason_category
    if payload.reason_details is not None:
        zone.reason_details = payload.reason_details

    reroute_needed = False
    if payload.polygon_geojson is not None:
        try:
            zone.polygon_geojson = normalize_and_validate_polygon(payload.polygon_geojson)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
        reroute_needed = True

    zone.updated_at = utc_now()
    if reroute_needed:
        try:
            await reroute_trip_in_db(db, trip, commit=False)
        except ValhallaError as exc:
            await db.rollback()
            code = status.HTTP_422_UNPROCESSABLE_CONTENT if exc.is_exclude_polygon_error else exc.status_code
            raise HTTPException(status_code=code, detail=exc.message) from exc

    trip.updated_at = utc_now()
    await db.commit()
    refreshed = await load_trip_full(db, trip.id)
    assert refreshed is not None
    saved_zone = next(z for z in refreshed.avoid_zones if z.id == zone_id)
    return AvoidZoneMutationResponse(
        data=serialize_trip_detail(refreshed, user.id),
        avoid_zone=serialize_avoid_zone(saved_zone),
    )


@router.delete("/{zone_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_avoid_zone(
    trip_id: int,
    zone_id: int,
    user: User = Depends(get_verified_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    trip = assert_trip_avoid_zone_editor(await load_trip_full(db, trip_id), user.id)
    zone = next((z for z in trip.avoid_zones if z.id == zone_id), None)
    if zone is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Zone à éviter introuvable.")

    trip.avoid_zones.remove(zone)
    await db.delete(zone)
    await db.flush()

    try:
        await reroute_trip_in_db(db, trip, commit=False)
    except ValhallaError as exc:
        await db.rollback()
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    trip.updated_at = utc_now()
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
