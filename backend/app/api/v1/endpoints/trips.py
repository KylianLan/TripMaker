from __future__ import annotations

import asyncio
import json
import logging
import uuid
from datetime import datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

import app.core.database as db_module
from app.api.deps import get_db, get_verified_user
from app.core.security import ensure_utc, to_utc_iso, utc_now
from app.models.generation_job import TripGenerationJob
from app.models.trip import Trip
from app.models.trip_avoid_zone import TripAvoidZone
from app.models.trip_member import TripMember
from app.models.trip_stop import TripStop
from app.models.user import User
from app.schemas.avoid_zone import AvoidZoneOut
from app.schemas.geo import GeoPoint
from app.schemas.social import TripMemberOut, UserBriefOut
from app.schemas.trip import (
    NavigationBundleOut,
    NavigationBundleResponse,
    PastRecapResponse,
    PastRecapStats,
    RerouteRequest,
    RerouteResponse,
    RerouteResultOut,
    TripDetailOut,
    TripDetailResponse,
    TripFromRecordingRequest,
    TripGenerateJobResponse,
    TripGenerateJobStatusResponse,
    TripGenerateRequest,
    TripGenerationJobItemOut,
    TripGenerationJobListResponse,
    TripListItemOut,
    TripListResponse,
    TripStopOut,
    TripUpdateRequest,
)
from app.services.external_gps_service import build_external_gps_links
from app.services.geo_utils import (
    compute_bbox,
    haversine_meters,
    normalize_and_validate_polygon,
    resolve_max_passengers,
    slugify,
)
from app.services.gpx_service import build_gpx
from app.services.tiles_service import TilesUnavailableError, get_or_create_tiles
from app.services.trip_generator import (
    PROGRESS_MAP,
    STATUS_MESSAGES,
    reroute_trip_in_db,
    run_trip_generation,
)
from app.services.valhalla_service import (
    ValhallaError,
    compute_route,
    enrich_valhalla_traffic_controls,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/trips", tags=["Trips"])


def _trip_load_options():
    return (
        selectinload(Trip.creator),
        selectinload(Trip.stops),
        selectinload(Trip.avoid_zones),
        selectinload(Trip.members).selectinload(TripMember.user),
    )


async def load_trip_full(db: AsyncSession, trip_id: int) -> Trip | None:
    stmt = select(Trip).options(*_trip_load_options()).where(Trip.id == trip_id)
    return (await db.execute(stmt)).scalar_one_or_none()


def get_member_for_user(trip: Trip, user_id: int) -> TripMember | None:
    for m in trip.members:
        if m.user_id == user_id:
            return m
    return None


def assert_trip_view_access(trip: Trip | None, user_id: int) -> Trip:
    if trip is None or trip.deleted_at is not None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Voyage introuvable.")
    if trip.creator_id == user_id:
        return trip
    member = get_member_for_user(trip, user_id)
    if member is not None and member.status in ("accepted", "pending"):
        return trip
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Accès refusé à ce voyage.")


def assert_trip_owner(trip: Trip | None, user_id: int) -> Trip:
    if trip is None or trip.deleted_at is not None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Voyage introuvable.")
    if trip.creator_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Seul le créateur du voyage peut effectuer cette action.",
        )
    return trip


def assert_trip_avoid_zone_editor(trip: Trip | None, user_id: int) -> Trip:
    if trip is None or trip.deleted_at is not None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Voyage introuvable.")
    if trip.creator_id == user_id:
        return trip
    member = get_member_for_user(trip, user_id)
    if member is not None and member.role == "traveler" and member.status == "accepted":
        return trip
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Seul le créateur ou un voyageur accepté peut modifier les zones à éviter.",
    )


async def count_active_travelers(db: AsyncSession, trip_id: int) -> int:
    stmt = select(func.count()).select_from(TripMember).where(
        TripMember.trip_id == trip_id,
        TripMember.role == "traveler",
        TripMember.status.in_(["accepted", "pending"]),
    )
    invited = (await db.execute(stmt)).scalar_one()
    return 1 + int(invited)


def serialize_avoid_zone(zone: TripAvoidZone) -> AvoidZoneOut:
    return AvoidZoneOut(
        id=zone.id,
        trip_id=zone.trip_id,
        created_by=zone.created_by,
        label=zone.label,
        reason_category=zone.reason_category,  # type: ignore[arg-type]
        reason_details=zone.reason_details,
        polygon_geojson=zone.polygon_geojson,
        created_at=to_utc_iso(zone.created_at) or "",
        updated_at=to_utc_iso(zone.updated_at) or "",
    )


def serialize_stop(stop: Any) -> TripStopOut:
    return TripStopOut(
        id=stop.id,
        poi_id=stop.poi_id,
        position=stop.position,
        name=stop.name,
        category=stop.category,
        latitude=float(stop.latitude),
        longitude=float(stop.longitude),
        ai_story=stop.ai_story,
        suggested_duration_minutes=stop.suggested_duration_minutes,
        distance_from_prev_meters=stop.distance_from_prev_meters,
        duration_from_prev_seconds=stop.duration_from_prev_seconds,
        image_url=stop.image_url,
        wikipedia_url=stop.wikipedia_url,
    )


def serialize_trip_list_item(trip: Trip, current_user_id: int) -> TripListItemOut:
    is_owner = trip.creator_id == current_user_id
    member = get_member_for_user(trip, current_user_id)
    stops = sorted(trip.stops, key=lambda s: s.position)
    cover_image = next((s.image_url for s in stops if s.image_url), None)
    return TripListItemOut(
        id=trip.id,
        title=trip.title,
        summary=trip.summary,
        transport_mode=trip.transport_mode,  # type: ignore[arg-type]
        themes=list(trip.themes_json or []),
        avoid_highways=bool(trip.avoid_highways),
        avoid_tolls=bool(trip.avoid_tolls),
        max_passengers=trip.max_passengers,
        status=trip.status,  # type: ignore[arg-type]
        source=(trip.source or "generated"),  # type: ignore[arg-type]
        total_distance_meters=trip.total_distance_meters,
        total_duration_seconds=trip.total_duration_seconds,
        start_label=trip.start_label,
        end_label=trip.end_label,
        stops_count=len(stops),
        cover_image_url=cover_image,
        is_owner=is_owner,
        my_role="owner" if is_owner else (member.role if member else None),
        my_member_status="accepted" if is_owner else (member.status if member else None),
        updated_at=to_utc_iso(trip.updated_at) or "",
        deleted_at=to_utc_iso(trip.deleted_at),
        scheduled_end_at=to_utc_iso(trip.scheduled_end_at),
        completed_at=to_utc_iso(trip.completed_at),
    )


def _parse_json_safe(raw: str | None) -> dict[str, Any] | None:
    if not raw:
        return None
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else None
    except Exception:
        return None


def serialize_trip_detail(trip: Trip, current_user_id: int) -> TripDetailOut:
    is_owner = trip.creator_id == current_user_id
    member = get_member_for_user(trip, current_user_id)
    stops = sorted(trip.stops, key=lambda s: s.position)

    visible_members: list[TripMemberOut] = []
    for m in trip.members:
        if m.status in ("revoked", "declined", "left") and not is_owner:
            continue
        if m.status in ("revoked", "declined", "left") and is_owner:
            continue
        visible_members.append(
            TripMemberOut(
                user=UserBriefOut(id=m.user.id, name=m.user.name, email=m.user.email),
                role=m.role,  # type: ignore[arg-type]
                status=m.status,  # type: ignore[arg-type]
                responded_at=to_utc_iso(m.responded_at),
            )
        )

    return TripDetailOut(
        id=trip.id,
        title=trip.title,
        summary=trip.summary,
        transport_mode=trip.transport_mode,  # type: ignore[arg-type]
        themes=list(trip.themes_json or []),
        avoid_highways=bool(trip.avoid_highways),
        avoid_tolls=bool(trip.avoid_tolls),
        max_passengers=trip.max_passengers,
        status=trip.status,  # type: ignore[arg-type]
        source=(trip.source or "generated"),  # type: ignore[arg-type]
        total_distance_meters=trip.total_distance_meters,
        total_duration_seconds=trip.total_duration_seconds,
        max_distance_meters=trip.max_distance_meters,
        max_duration_seconds=trip.max_duration_seconds,
        start=GeoPoint(
            label=trip.start_label,
            latitude=float(trip.start_lat),
            longitude=float(trip.start_lng),
        ),
        end=GeoPoint(
            label=trip.end_label,
            latitude=float(trip.end_lat),
            longitude=float(trip.end_lng),
        ),
        bbox=trip.bbox_json,
        route_geojson=_parse_json_safe(trip.route_geojson),
        scheduled_end_at=to_utc_iso(trip.scheduled_end_at),
        completed_at=to_utc_iso(trip.completed_at),
        deleted_at=to_utc_iso(trip.deleted_at),
        created_at=to_utc_iso(trip.created_at) or "",
        updated_at=to_utc_iso(trip.updated_at) or "",
        llm_model_used=trip.llm_model_used,
        creator=UserBriefOut(
            id=trip.creator.id,
            name=trip.creator.name,
            email=trip.creator.email,
        ),
        is_owner=is_owner,
        my_role="owner" if is_owner else (member.role if member else None),
        my_member_status="accepted" if is_owner else (member.status if member else None),
        stops=[serialize_stop(s) for s in stops],
        avoid_zones=[serialize_avoid_zone(z) for z in trip.avoid_zones],
        members=visible_members,
        external_gps_links=build_external_gps_links(trip),
    )


async def _auto_complete_expired_trips(db: AsyncSession) -> None:
    now = utc_now()
    stmt = select(Trip).where(
        Trip.deleted_at.is_(None),
        Trip.status.in_(["planned", "in_progress"]),
        Trip.scheduled_end_at.is_not(None),
        Trip.scheduled_end_at <= now,
    )
    expired = (await db.execute(stmt)).scalars().all()
    if expired:
        for t in expired:
            t.status = "completed"
            t.completed_at = t.scheduled_end_at or now
            t.updated_at = now
        await db.commit()


@router.post("/generate", response_model=TripGenerateJobResponse, status_code=status.HTTP_202_ACCEPTED)
async def generate_trip(
    payload: TripGenerateRequest,
    user: User = Depends(get_verified_user),
    db: AsyncSession = Depends(get_db),
) -> TripGenerateJobResponse:
    # Validate avoid zone polygons eagerly
    normalized_zones = []
    for z in payload.avoid_zones:
        try:
            poly = normalize_and_validate_polygon(z.polygon_geojson)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
        normalized_zones.append(
            {
                "label": z.label,
                "reason_category": z.reason_category,
                "reason_details": z.reason_details,
                "polygon_geojson": poly,
            }
        )

    effective_capacity: int | None
    if payload.transport_mode == "car":
        effective_capacity = payload.car_capacity or user.default_car_capacity
    elif payload.transport_mode == "motorcycle":
        effective_capacity = 2
    else:
        effective_capacity = None

    req_dict: dict[str, Any] = {
        "transport_mode": payload.transport_mode,
        "car_capacity": effective_capacity,
        "start": payload.start.model_dump(),
        "end": payload.end.model_dump(),
        "max_distance_km": payload.max_distance_km,
        "max_duration_minutes": payload.max_duration_minutes,
        "departure_at": to_utc_iso(payload.departure_at) if payload.departure_at else to_utc_iso(utc_now()),
        "avoid_zones": normalized_zones,
        "themes": list(dict.fromkeys(payload.themes)),
        "avoid_highways": False if payload.transport_mode == "bike" else bool(payload.avoid_highways),
        "avoid_tolls": False if payload.transport_mode == "bike" else bool(payload.avoid_tolls),
        "custom_stops": [s.model_dump() for s in payload.custom_stops],
    }

    job_id = str(uuid.uuid4())
    job = TripGenerationJob(
        id=job_id,
        user_id=user.id,
        status="queued",
        request_payload=req_dict,
    )
    db.add(job)
    await db.commit()

    asyncio.create_task(run_trip_generation(job_id))

    return TripGenerateJobResponse(
        job_id=job_id,
        status="queued",
        stream_url=f"/api/v1/trips/generate/{job_id}/stream",
    )


@router.get("/generate/{job_id}", response_model=TripGenerateJobStatusResponse)
async def get_generation_job(
    job_id: str,
    user: User = Depends(get_verified_user),
    db: AsyncSession = Depends(get_db),
) -> TripGenerateJobStatusResponse:
    job = (
        await db.execute(select(TripGenerationJob).where(TripGenerationJob.id == job_id))
    ).scalar_one_or_none()
    if job is None or job.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job de génération introuvable.")
    return TripGenerateJobStatusResponse(
        job_id=job.id,
        status=job.status,  # type: ignore[arg-type]
        message=job.error_message if job.status == "failed" and job.error_message else STATUS_MESSAGES.get(job.status, ""),
        progress=PROGRESS_MAP.get(job.status, 0),
        trip_id=job.trip_id,
        error_message=job.error_message,
    )


@router.get("/generate/{job_id}/stream")
async def stream_generation_job(
    job_id: str,
    user: User = Depends(get_verified_user),
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    job = (
        await db.execute(select(TripGenerationJob).where(TripGenerationJob.id == job_id))
    ).scalar_one_or_none()
    if job is None or job.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job de génération introuvable.")

    async def event_generator():
        last_status: str | None = None
        last_ping = asyncio.get_event_loop().time()
        while True:
            async with db_module.SessionLocal() as poll_db:
                row = (
                    await poll_db.execute(select(TripGenerationJob).where(TripGenerationJob.id == job_id))
                ).scalar_one_or_none()
            if row is None:
                data = json.dumps({"status": "failed", "message": "Job introuvable.", "progress": 100})
                yield f"event: failed\ndata: {data}\n\n"
                return

            if row.status != last_status:
                last_status = row.status
                progress = PROGRESS_MAP.get(row.status, 0)
                if row.status == "completed":
                    data = json.dumps({"status": "completed", "progress": 100, "trip_id": row.trip_id})
                    yield f"event: completed\ndata: {data}\n\n"
                    return
                if row.status == "failed":
                    data = json.dumps(
                        {
                            "status": "failed",
                            "message": row.error_message or STATUS_MESSAGES["failed"],
                            "progress": progress,
                        }
                    )
                    yield f"event: failed\ndata: {data}\n\n"
                    return
                data = json.dumps(
                    {
                        "status": row.status,
                        "message": STATUS_MESSAGES.get(row.status, ""),
                        "progress": progress,
                    }
                )
                yield f"event: status\ndata: {data}\n\n"

            now_mono = asyncio.get_event_loop().time()
            if (now_mono - last_ping) >= 15.0:
                last_ping = now_mono
                yield ": ping\n\n"

            await asyncio.sleep(1.0)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )


def _serialize_generation_job(job: TripGenerationJob) -> TripGenerationJobItemOut:
    payload = job.request_payload or {}
    start_info = payload.get("start") if isinstance(payload.get("start"), dict) else {}
    end_info = payload.get("end") if isinstance(payload.get("end"), dict) else {}
    transport_mode = str(payload.get("transport_mode") or "car")
    if transport_mode not in ("car", "motorcycle", "bike"):
        transport_mode = "car"
    raw_dist = payload.get("max_distance_km")
    max_distance_km: float | None
    if raw_dist is None:
        max_distance_km = None
    else:
        try:
            max_distance_km = float(raw_dist)
        except (TypeError, ValueError):
            max_distance_km = None
    raw_dur = payload.get("max_duration_minutes")
    max_duration_minutes: int | None
    if raw_dur is None:
        max_duration_minutes = None
    else:
        try:
            max_duration_minutes = int(raw_dur)
        except (TypeError, ValueError):
            max_duration_minutes = None

    return TripGenerationJobItemOut(
        job_id=job.id,
        status=job.status,  # type: ignore[arg-type]
        message=job.error_message if job.status == "failed" and job.error_message else STATUS_MESSAGES.get(job.status, ""),
        progress=PROGRESS_MAP.get(job.status, 0),
        trip_id=job.trip_id,
        error_message=job.error_message,
        transport_mode=transport_mode,  # type: ignore[arg-type]
        themes=list(payload.get("themes") or []),
        avoid_highways=bool(payload.get("avoid_highways", False)) if transport_mode != "bike" else False,
        avoid_tolls=bool(payload.get("avoid_tolls", False)) if transport_mode != "bike" else False,
        start_label=str(start_info.get("label") or "Départ"),
        end_label=str(end_info.get("label") or start_info.get("label") or "Arrivée"),
        max_distance_km=max_distance_km,
        max_duration_minutes=max_duration_minutes,
        request_payload=payload,
        created_at=to_utc_iso(job.created_at) or "",
        started_at=to_utc_iso(job.started_at),
        completed_at=to_utc_iso(job.completed_at),
    )


@router.get("/generation-jobs", response_model=TripGenerationJobListResponse)
async def list_generation_jobs(
    user: User = Depends(get_verified_user),
    db: AsyncSession = Depends(get_db),
) -> TripGenerationJobListResponse:
    now = utc_now()
    stale_cutoff = now - timedelta(minutes=10)
    stale_stmt = select(TripGenerationJob).where(
        TripGenerationJob.user_id == user.id,
        TripGenerationJob.status.in_(["queued", "fetching_pois", "llm_selecting", "routing"]),
        TripGenerationJob.created_at < stale_cutoff,
    )
    stale_jobs = (await db.execute(stale_stmt)).scalars().all()
    if stale_jobs:
        for sj in stale_jobs:
            sj.status = "failed"
            sj.error_message = "La génération a été interrompue (délai dépassé ou redémarrage du serveur)."
            sj.completed_at = now
        await db.commit()

    stmt = (
        select(TripGenerationJob)
        .where(
            TripGenerationJob.user_id == user.id,
            TripGenerationJob.status.in_(["queued", "fetching_pois", "llm_selecting", "routing", "failed"]),
        )
        .order_by(TripGenerationJob.created_at.desc())
        .limit(20)
    )
    jobs = (await db.execute(stmt)).scalars().all()
    return TripGenerationJobListResponse(data=[_serialize_generation_job(j) for j in jobs])


@router.post(
    "/generation-jobs/{job_id}/retry",
    response_model=TripGenerateJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def retry_generation_job(
    job_id: str,
    user: User = Depends(get_verified_user),
    db: AsyncSession = Depends(get_db),
) -> TripGenerateJobResponse:
    job = (
        await db.execute(select(TripGenerationJob).where(TripGenerationJob.id == job_id))
    ).scalar_one_or_none()
    if job is None or job.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job de génération introuvable.")
    if job.status != "failed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Seule une génération en échec peut être relancée.",
        )

    payload_copy = dict(job.request_payload or {})
    await db.delete(job)
    new_job_id = str(uuid.uuid4())
    new_job = TripGenerationJob(
        id=new_job_id,
        user_id=user.id,
        status="queued",
        request_payload=payload_copy,
    )
    db.add(new_job)
    await db.commit()

    asyncio.create_task(run_trip_generation(new_job_id))

    return TripGenerateJobResponse(
        job_id=new_job_id,
        status="queued",
        stream_url=f"/api/v1/trips/generate/{new_job_id}/stream",
    )


@router.delete("/generation-jobs/{job_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_generation_job(
    job_id: str,
    user: User = Depends(get_verified_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    job = (
        await db.execute(select(TripGenerationJob).where(TripGenerationJob.id == job_id))
    ).scalar_one_or_none()
    if job is None or job.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job de génération introuvable.")
    await db.delete(job)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/past-recap", response_model=PastRecapResponse)
async def get_past_recap(
    user: User = Depends(get_verified_user),
    db: AsyncSession = Depends(get_db),
) -> PastRecapResponse:
    await _auto_complete_expired_trips(db)
    one_month_ago = utc_now() - timedelta(days=30)
    stmt = (
        select(Trip)
        .options(*_trip_load_options())
        .outerjoin(
            TripMember,
            and_(TripMember.trip_id == Trip.id, TripMember.user_id == user.id),
        )
        .where(
            Trip.deleted_at.is_(None),
            Trip.status == "completed",
            Trip.completed_at.is_not(None),
            Trip.completed_at <= one_month_ago,
            or_(
                Trip.creator_id == user.id,
                and_(TripMember.role == "traveler", TripMember.status == "accepted"),
            ),
        )
        .distinct()
        .order_by(Trip.completed_at.desc())
    )
    trips = (await db.execute(stmt)).scalars().unique().all()
    items = [serialize_trip_list_item(t, user.id) for t in trips]
    stats = PastRecapStats(
        trips_count=len(trips),
        total_distance_meters=sum(t.total_distance_meters for t in trips),
        total_duration_seconds=sum(t.total_duration_seconds for t in trips),
    )
    return PastRecapResponse(data=items, stats=stats)


@router.get("", response_model=TripListResponse)
async def list_trips(
    updated_after: str | None = Query(default=None),
    user: User = Depends(get_verified_user),
    db: AsyncSession = Depends(get_db),
) -> TripListResponse:
    await _auto_complete_expired_trips(db)

    if updated_after:
        try:
            since = ensure_utc(datetime.fromisoformat(updated_after.replace("Z", "+00:00")))
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Paramètre 'updated_after' invalide (format ISO 8601 UTC attendu).",
            ) from exc
        stmt = (
            select(Trip)
            .options(*_trip_load_options())
            .outerjoin(
                TripMember,
                and_(TripMember.trip_id == Trip.id, TripMember.user_id == user.id),
            )
            .where(
                Trip.updated_at > since,
                or_(
                    Trip.creator_id == user.id,
                    TripMember.user_id == user.id,
                ),
            )
            .distinct()
            .order_by(Trip.updated_at.desc())
        )
    else:
        stmt = (
            select(Trip)
            .options(*_trip_load_options())
            .outerjoin(
                TripMember,
                and_(TripMember.trip_id == Trip.id, TripMember.user_id == user.id),
            )
            .where(
                Trip.deleted_at.is_(None),
                Trip.status.in_(["planned", "in_progress"]),
                or_(
                    Trip.creator_id == user.id,
                    TripMember.status.in_(["accepted", "pending"]),
                ),
            )
            .distinct()
            .order_by(Trip.updated_at.desc())
        )

    trips = (await db.execute(stmt)).scalars().unique().all()
    return TripListResponse(data=[serialize_trip_list_item(t, user.id) for t in trips])


@router.post("/from-recording", response_model=TripDetailResponse, status_code=status.HTTP_201_CREATED)
async def create_trip_from_recording(
    payload: TripFromRecordingRequest,
    user: User = Depends(get_verified_user),
    db: AsyncSession = Depends(get_db),
) -> TripDetailResponse:
    title = payload.title.strip()
    if not title:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Le titre du trajet ne peut pas être vide.",
        )

    clean_coords: list[list[float]] = []
    for pt in payload.coordinates:
        if not isinstance(pt, (list, tuple)) or len(pt) < 2:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Chaque coordonnée doit être au format [longitude, latitude].",
            )
        lng = float(pt[0])
        lat = float(pt[1])
        if not (-180.0 <= lng <= 180.0 and -90.0 <= lat <= 90.0):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Coordonnées hors limites (lon: [-180,180], lat: [-90,90]).",
            )
        clean_coords.append([round(lng, 6), round(lat, 6)])

    computed_dist = 0
    for i in range(1, len(clean_coords)):
        c0 = clean_coords[i - 1]
        c1 = clean_coords[i]
        computed_dist += int(round(haversine_meters(c0[1], c0[0], c1[1], c1[0])))

    total_distance = (
        int(payload.total_distance_meters)
        if payload.total_distance_meters is not None and payload.total_distance_meters > 0
        else computed_dist
    )
    bbox = compute_bbox(clean_coords)
    route_geojson_str = json.dumps({"type": "LineString", "coordinates": clean_coords})
    valhalla_str = (
        json.dumps(payload.valhalla_response)
        if isinstance(payload.valhalla_response, dict)
        else None
    )

    car_cap = payload.car_capacity or user.default_car_capacity
    max_passengers = resolve_max_passengers(payload.transport_mode, int(car_cap))
    start_lng, start_lat = clean_coords[0][0], clean_coords[0][1]
    end_lng, end_lat = clean_coords[-1][0], clean_coords[-1][1]
    start_label = (payload.start_label or "").strip() or f"Départ ({start_lat:.4f}, {start_lng:.4f})"
    end_label = (payload.end_label or "").strip() or f"Arrivée ({end_lat:.4f}, {end_lng:.4f})"
    now = utc_now()

    trip = Trip(
        creator_id=user.id,
        title=title,
        summary=(payload.summary.strip() if payload.summary and payload.summary.strip() else None),
        transport_mode=payload.transport_mode,
        max_passengers=max_passengers,
        themes_json=[],
        avoid_highways=False if payload.transport_mode == "bike" else bool(payload.avoid_highways),
        avoid_tolls=False if payload.transport_mode == "bike" else bool(payload.avoid_tolls),
        start_label=start_label,
        start_lat=start_lat,
        start_lng=start_lng,
        end_label=end_label,
        end_lat=end_lat,
        end_lng=end_lng,
        max_distance_meters=max(1000, total_distance),
        max_duration_seconds=None,
        total_distance_meters=total_distance,
        total_duration_seconds=int(payload.total_duration_seconds),
        bbox_json=bbox,
        route_geojson=route_geojson_str,
        valhalla_response=valhalla_str,
        status=payload.status,
        source="live_recorded",
        completed_at=(now if payload.status == "completed" else None),
    )
    db.add(trip)
    await db.flush()

    for idx, st in enumerate(payload.stops, start=1):
        db.add(
            TripStop(
                trip_id=trip.id,
                position=idx,
                name=(st.label or "").strip() or f"Étape {idx}",
                category="custom",
                latitude=st.latitude,
                longitude=st.longitude,
                suggested_duration_minutes=15,
            )
        )

    await db.commit()
    loaded = await load_trip_full(db, trip.id)
    assert loaded is not None
    return TripDetailResponse(data=serialize_trip_detail(loaded, user.id))


@router.get("/{trip_id}", response_model=TripDetailResponse)
async def get_trip(
    trip_id: int,
    user: User = Depends(get_verified_user),
    db: AsyncSession = Depends(get_db),
) -> TripDetailResponse:
    await _auto_complete_expired_trips(db)
    trip = assert_trip_view_access(await load_trip_full(db, trip_id), user.id)
    return TripDetailResponse(data=serialize_trip_detail(trip, user.id))


@router.patch("/{trip_id}", response_model=TripDetailResponse)
async def update_trip(
    trip_id: int,
    payload: TripUpdateRequest,
    user: User = Depends(get_verified_user),
    db: AsyncSession = Depends(get_db),
) -> TripDetailResponse:
    trip = assert_trip_owner(await load_trip_full(db, trip_id), user.id)

    reroute_needed = False
    if payload.title is not None:
        cleaned_title = payload.title.strip()
        if not cleaned_title:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Le titre du voyage ne peut pas être vide.",
            )
        trip.title = cleaned_title
    if payload.status is not None:
        if trip.status in ("completed", "cancelled"):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Impossible de modifier le statut d'un voyage terminé ou annulé.",
            )
        trip.status = payload.status

    new_mode = payload.transport_mode or trip.transport_mode
    if payload.transport_mode is not None or payload.car_capacity is not None:
        car_cap = payload.car_capacity or trip.max_passengers or user.default_car_capacity
        new_max = resolve_max_passengers(new_mode, int(car_cap))
        travelers_count = await count_active_travelers(db, trip.id)
        if new_max is not None and travelers_count > new_max:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Capacité insuffisante ({new_max} places) pour les {travelers_count} voyageur(s) "
                    f"actuels (créateur inclus)."
                ),
            )
        if new_mode != trip.transport_mode:
            trip.transport_mode = new_mode
            reroute_needed = True
        trip.max_passengers = new_max

    new_avoid_highways = (
        False
        if new_mode == "bike"
        else (bool(payload.avoid_highways) if payload.avoid_highways is not None else bool(trip.avoid_highways))
    )
    new_avoid_tolls = (
        False
        if new_mode == "bike"
        else (bool(payload.avoid_tolls) if payload.avoid_tolls is not None else bool(trip.avoid_tolls))
    )
    if new_avoid_highways != bool(trip.avoid_highways):
        trip.avoid_highways = new_avoid_highways
        reroute_needed = True
    if new_avoid_tolls != bool(trip.avoid_tolls):
        trip.avoid_tolls = new_avoid_tolls
        reroute_needed = True

    if reroute_needed:
        try:
            await reroute_trip_in_db(db, trip, commit=False)
        except ValhallaError as exc:
            await db.rollback()
            raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    trip.updated_at = utc_now()
    await db.commit()
    refreshed = await load_trip_full(db, trip.id)
    assert refreshed is not None
    return TripDetailResponse(data=serialize_trip_detail(refreshed, user.id))


@router.post("/{trip_id}/complete", response_model=TripDetailResponse)
async def complete_trip(
    trip_id: int,
    user: User = Depends(get_verified_user),
    db: AsyncSession = Depends(get_db),
) -> TripDetailResponse:
    trip = assert_trip_owner(await load_trip_full(db, trip_id), user.id)
    now = utc_now()
    trip.status = "completed"
    trip.completed_at = now
    trip.updated_at = now
    await db.commit()
    refreshed = await load_trip_full(db, trip.id)
    assert refreshed is not None
    return TripDetailResponse(data=serialize_trip_detail(refreshed, user.id))


@router.delete("/{trip_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_trip(
    trip_id: int,
    user: User = Depends(get_verified_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    trip = await load_trip_full(db, trip_id)
    if trip is None or trip.deleted_at is not None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Voyage introuvable.")

    now = utc_now()
    if trip.creator_id == user.id:
        trip.status = "cancelled"
        trip.deleted_at = now
        trip.updated_at = now
        await db.commit()
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    member = get_member_for_user(trip, user.id)
    if member is None or member.status in ("revoked", "left", "declined"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Accès refusé à ce voyage.")

    member.status = "left"
    member.responded_at = now
    trip.updated_at = now
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{trip_id}/export/gpx")
async def export_trip_gpx(
    trip_id: int,
    user: User = Depends(get_verified_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    trip = assert_trip_view_access(await load_trip_full(db, trip_id), user.id)
    gpx_xml = build_gpx(trip)
    filename = f"tripmaker-{slugify(trip.title)}-{trip.id}.gpx"
    return Response(
        content=gpx_xml,
        media_type="application/gpx+xml",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/{trip_id}/navigation-bundle", response_model=NavigationBundleResponse)
async def get_navigation_bundle(
    trip_id: int,
    user: User = Depends(get_verified_user),
    db: AsyncSession = Depends(get_db),
) -> NavigationBundleResponse:
    trip = assert_trip_view_access(await load_trip_full(db, trip_id), user.id)
    stops = sorted(trip.stops, key=lambda s: s.position)
    valhalla_data = _parse_json_safe(trip.valhalla_response)
    if isinstance(valhalla_data, dict):
        legs = (valhalla_data.get("trip") or {}).get("legs")
        if isinstance(legs, list) and any(
            isinstance(leg, dict) and "tm_traffic_controls" not in leg for leg in legs
        ):
            try:
                updated = await enrich_valhalla_traffic_controls(valhalla_data, timeout=8.0)
                if updated:
                    trip.valhalla_response = json.dumps(valhalla_data)
                    await db.commit()
            except Exception as exc:
                logger.debug("Lazy traffic controls enrichment skipped for trip %s: %s", trip_id, exc)
    return NavigationBundleResponse(
        data=NavigationBundleOut(
            trip_id=trip.id,
            title=trip.title,
            transport_mode=trip.transport_mode,  # type: ignore[arg-type]
            bbox=trip.bbox_json,
            route_geojson=_parse_json_safe(trip.route_geojson),
            valhalla_response=valhalla_data,
            stops=[serialize_stop(s) for s in stops],
            total_distance_meters=trip.total_distance_meters,
            total_duration_seconds=trip.total_duration_seconds,
            avoid_zones=[serialize_avoid_zone(z) for z in trip.avoid_zones],
            updated_at=to_utc_iso(trip.updated_at) or "",
        )
    )


@router.post("/{trip_id}/reroute", response_model=RerouteResponse)
async def reroute_trip(
    trip_id: int,
    payload: RerouteRequest,
    user: User = Depends(get_verified_user),
    db: AsyncSession = Depends(get_db),
) -> RerouteResponse:
    trip = assert_trip_view_access(await load_trip_full(db, trip_id), user.id)
    stops = sorted(trip.stops, key=lambda s: s.position)
    if payload.remaining_stop_ids is not None:
        by_id = {s.id: s for s in stops}
        selected_stops = [by_id[sid] for sid in payload.remaining_stop_ids if sid in by_id]
    else:
        selected_stops = stops

    waypoints: list[tuple[float, float]] = [(payload.latitude, payload.longitude)]
    for s in selected_stops:
        waypoints.append((float(s.latitude), float(s.longitude)))
    waypoints.append((float(trip.end_lat), float(trip.end_lng)))

    avoid_polygons = [z.polygon_geojson for z in trip.avoid_zones]
    trip_themes = list(trip.themes_json or [])
    avoid_highways = bool(trip.avoid_highways) if trip.transport_mode != "bike" else False
    avoid_tolls = bool(trip.avoid_tolls) if trip.transport_mode != "bike" else False
    try:
        route = await compute_route(
            waypoints,
            trip.transport_mode,
            avoid_polygons,
            themes=trip_themes or None,
            avoid_highways=avoid_highways,
            avoid_tolls=avoid_tolls,
        )
    except ValhallaError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    return RerouteResponse(
        data=RerouteResultOut(
            valhalla_response=route.raw_response,
            route_geojson=route.route_geojson,
            total_distance_meters=route.total_distance_meters,
            total_duration_seconds=route.total_duration_seconds,
        )
    )


@router.get("/{trip_id}/offline/tiles")
async def download_offline_tiles(
    trip_id: int,
    user: User = Depends(get_verified_user),
    db: AsyncSession = Depends(get_db),
) -> FileResponse:
    trip = assert_trip_view_access(await load_trip_full(db, trip_id), user.id)
    try:
        tiles_path = await get_or_create_tiles(trip)
    except TilesUnavailableError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=exc.message) from exc

    return FileResponse(
        path=tiles_path,
        media_type="application/octet-stream",
        filename=f"tripmaker-{trip.id}.pmtiles",
    )
