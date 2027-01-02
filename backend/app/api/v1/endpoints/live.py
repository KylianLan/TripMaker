from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_db, get_verified_user
from app.core.security import ensure_utc, to_utc_iso, utc_now
from app.models.live_report import LiveReport
from app.models.user import User
from app.schemas.live import (
    LiveReportCreateRequest,
    LiveReportListResponse,
    LiveReportOut,
    LiveReportSingleResponse,
    LiveRouteOut,
    LiveRouteRequest,
    LiveRouteResponse,
)
from app.schemas.trip import TripStopOut
from app.services.valhalla_service import ValhallaError, compute_route

router = APIRouter(prefix="/live", tags=["Live"])

LIVE_REPORT_TTL: dict[str, timedelta | None] = {
    "slowdown": timedelta(minutes=30),
    "danger": timedelta(hours=2),
    "roadworks": timedelta(hours=24),
    "radar": None,
}


def serialize_live_report(report: LiveReport, current_user_id: int) -> LiveReportOut:
    return LiveReportOut(
        id=report.id,
        category=report.category,  # type: ignore[arg-type]
        latitude=float(report.latitude),
        longitude=float(report.longitude),
        note=report.note,
        author_name=report.user.name if report.user else "Voyageur",
        is_mine=(report.user_id == current_user_id),
        created_at=to_utc_iso(report.created_at) or "",
        expires_at=to_utc_iso(report.expires_at) if report.expires_at is not None else None,
    )


@router.post("/route", response_model=LiveRouteResponse)
async def compute_live_route(
    payload: LiveRouteRequest,
    _user: User = Depends(get_verified_user),
) -> LiveRouteResponse:
    waypoints: list[tuple[float, float]] = [
        (payload.origin.latitude, payload.origin.longitude),
        *[(w.latitude, w.longitude) for w in payload.waypoints],
        (payload.destination.latitude, payload.destination.longitude),
    ]
    avoid_hw = False if payload.transport_mode == "bike" else bool(payload.avoid_highways)
    avoid_tl = False if payload.transport_mode == "bike" else bool(payload.avoid_tolls)

    try:
        route = await compute_route(
            waypoints,
            payload.transport_mode,
            avoid_highways=avoid_hw,
            avoid_tolls=avoid_tl,
        )
    except ValhallaError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    stops_out: list[TripStopOut] = []
    for idx, wp in enumerate(payload.waypoints):
        stops_out.append(
            TripStopOut(
                id=-(idx + 1),
                poi_id=None,
                position=idx + 1,
                name=(wp.label or "").strip() or f"Étape {idx + 1}",
                category="custom",
                latitude=wp.latitude,
                longitude=wp.longitude,
                ai_story=None,
                suggested_duration_minutes=10,
                distance_from_prev_meters=(
                    route.leg_distances_meters[idx] if idx < len(route.leg_distances_meters) else 0
                ),
                duration_from_prev_seconds=(
                    route.leg_durations_seconds[idx] if idx < len(route.leg_durations_seconds) else 0
                ),
                image_url=None,
                wikipedia_url=None,
            )
        )

    return LiveRouteResponse(
        data=LiveRouteOut(
            valhalla_response=route.raw_response,
            route_geojson=route.route_geojson,
            bbox=route.bbox,
            total_distance_meters=route.total_distance_meters,
            total_duration_seconds=route.total_duration_seconds,
            stops=stops_out,
        )
    )


@router.get("/reports", response_model=LiveReportListResponse)
async def list_live_reports(
    min_lat: float | None = Query(default=None, ge=-90.0, le=90.0),
    min_lng: float | None = Query(default=None, ge=-180.0, le=180.0),
    max_lat: float | None = Query(default=None, ge=-90.0, le=90.0),
    max_lng: float | None = Query(default=None, ge=-180.0, le=180.0),
    user: User = Depends(get_verified_user),
    db: AsyncSession = Depends(get_db),
) -> LiveReportListResponse:
    if min_lat is not None and max_lat is not None and min_lat > max_lat:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Paramètres bbox invalides : min_lat doit être inférieur ou égal à max_lat.",
        )
    if min_lng is not None and max_lng is not None and min_lng > max_lng:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Paramètres bbox invalides : min_lng doit être inférieur ou égal à max_lng.",
        )

    now = utc_now()
    # Lightweight cleanup of reports expired for more than 24h (never delete permanent radars)
    await db.execute(
        delete(LiveReport).where(
            LiveReport.expires_at.is_not(None),
            LiveReport.expires_at <= now - timedelta(hours=24),
        )
    )
    await db.commit()

    stmt = (
        select(LiveReport)
        .options(selectinload(LiveReport.user))
        .where(or_(LiveReport.expires_at.is_(None), LiveReport.expires_at > now))
    )
    if min_lat is not None:
        stmt = stmt.where(LiveReport.latitude >= min_lat)
    if max_lat is not None:
        stmt = stmt.where(LiveReport.latitude <= max_lat)
    if min_lng is not None:
        stmt = stmt.where(LiveReport.longitude >= min_lng)
    if max_lng is not None:
        stmt = stmt.where(LiveReport.longitude <= max_lng)

    stmt = stmt.order_by(LiveReport.created_at.desc()).limit(200)
    rows = (await db.execute(stmt)).scalars().all()
    return LiveReportListResponse(data=[serialize_live_report(r, user.id) for r in rows])


@router.post("/reports", response_model=LiveReportSingleResponse, status_code=status.HTTP_201_CREATED)
async def create_live_report(
    payload: LiveReportCreateRequest,
    user: User = Depends(get_verified_user),
    db: AsyncSession = Depends(get_db),
) -> LiveReportSingleResponse:
    now = utc_now()
    ttl = LIVE_REPORT_TTL[payload.category]

    if ttl is None:
        if payload.client_created_at is not None:
            client_dt = ensure_utc(payload.client_created_at)
            base_time = now if client_dt > now else client_dt
        else:
            base_time = now
        expires_at = None
        cleaned_note = None
    else:
        if payload.client_created_at is not None:
            client_dt = ensure_utc(payload.client_created_at)
            if client_dt > now:
                base_time = now
            elif client_dt + ttl <= now:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="Ce signalement hors-ligne a déjà expiré.",
                )
            else:
                base_time = client_dt
        else:
            base_time = now
        expires_at = base_time + ttl
        cleaned_note = payload.note.strip() if payload.note and payload.note.strip() else None

    report = LiveReport(
        user_id=user.id,
        category=payload.category,
        latitude=payload.latitude,
        longitude=payload.longitude,
        note=cleaned_note,
        created_at=base_time,
        expires_at=expires_at,
    )
    db.add(report)
    await db.commit()
    loaded = (
        await db.execute(
            select(LiveReport)
            .options(selectinload(LiveReport.user))
            .where(LiveReport.id == report.id)
        )
    ).scalar_one()
    return LiveReportSingleResponse(data=serialize_live_report(loaded, user.id))


@router.delete("/reports/{report_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_live_report(
    report_id: int,
    user: User = Depends(get_verified_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    report = (
        await db.execute(select(LiveReport).where(LiveReport.id == report_id))
    ).scalar_one_or_none()
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Signalement introuvable.",
        )
    if report.user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Vous ne pouvez supprimer que vos propres signalements.",
        )
    await db.delete(report)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
