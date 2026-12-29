from __future__ import annotations

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.deps import get_verified_user
from app.models.user import User
from app.schemas.geo import GeoResultListResponse, GeoResultResponse
from app.services import photon_service

router = APIRouter(prefix="/geo", tags=["Geo"])


@router.get("/autocomplete", response_model=GeoResultListResponse)
async def geo_autocomplete(
    q: str = Query(..., min_length=2, max_length=200),
    lat: float | None = Query(default=None, ge=-90.0, le=90.0),
    lng: float | None = Query(default=None, ge=-180.0, le=180.0),
    _user: User = Depends(get_verified_user),
) -> GeoResultListResponse:
    try:
        results = await photon_service.autocomplete(query=q, lat=lat, lng=lng)
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Service de géocodage Photon indisponible : {exc}",
        ) from exc
    return GeoResultListResponse(data=results)


@router.get("/reverse", response_model=GeoResultResponse)
async def geo_reverse(
    lat: float = Query(..., ge=-90.0, le=90.0),
    lng: float = Query(..., ge=-180.0, le=180.0),
    _user: User = Depends(get_verified_user),
) -> GeoResultResponse:
    try:
        result = await photon_service.reverse_geocode(lat=lat, lng=lng)
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Service de géocodage Photon indisponible : {exc}",
        ) from exc
    return GeoResultResponse(data=result)
