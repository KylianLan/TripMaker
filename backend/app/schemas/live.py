from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.geo import GeoPoint
from app.schemas.trip import TransportMode, TripStopOut

LiveReportCategory = Literal["slowdown", "danger", "roadworks", "radar"]


class LiveRouteRequest(BaseModel):
    origin: GeoPoint
    destination: GeoPoint
    waypoints: list[GeoPoint] = Field(default_factory=list, max_length=8)
    transport_mode: TransportMode = "car"
    avoid_highways: bool = False
    avoid_tolls: bool = False


class LiveRouteOut(BaseModel):
    valhalla_response: dict[str, Any]
    route_geojson: dict[str, Any]
    bbox: list[float] | None = None
    total_distance_meters: int
    total_duration_seconds: int
    stops: list[TripStopOut] = Field(default_factory=list)


class LiveRouteResponse(BaseModel):
    data: LiveRouteOut


class LiveReportCreateRequest(BaseModel):
    category: LiveReportCategory
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    note: str | None = Field(default=None, max_length=160)
    client_created_at: datetime | None = None


class LiveReportOut(BaseModel):
    id: int
    category: LiveReportCategory
    latitude: float
    longitude: float
    note: str | None = None
    author_name: str
    is_mine: bool
    created_at: str
    expires_at: str | None = None


class LiveReportSingleResponse(BaseModel):
    data: LiveReportOut


class LiveReportListResponse(BaseModel):
    data: list[LiveReportOut]
