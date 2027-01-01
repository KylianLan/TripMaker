from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

from app.schemas.avoid_zone import AvoidZoneCreate, AvoidZoneOut
from app.schemas.geo import GeoPoint
from app.schemas.social import TripMemberOut, UserBriefOut

TransportMode = Literal["car", "motorcycle", "bike"]
TripTheme = Literal[
    "forest",
    "countryside",
    "big_cities",
    "small_towns",
    "villages",
    "sea",
    "mountains",
    "heritage",
    "lakes_rivers",
]
TripStatus = Literal["planned", "in_progress", "completed", "cancelled"]
TripSource = Literal["generated", "live_recorded"]
JobStatus = Literal["queued", "fetching_pois", "llm_selecting", "routing", "completed", "failed"]


class TripGenerateRequest(BaseModel):
    transport_mode: TransportMode = "car"
    car_capacity: int | None = Field(default=None, ge=1, le=9)
    start: GeoPoint
    end: GeoPoint
    max_distance_km: float | None = Field(default=None, gt=0, le=1000)
    max_duration_minutes: int | None = Field(default=None, ge=15, le=1440)
    departure_at: datetime | None = None
    avoid_zones: list[AvoidZoneCreate] = Field(default_factory=list)
    themes: list[TripTheme] = Field(default_factory=list, max_length=4)
    avoid_highways: bool = False
    avoid_tolls: bool = False
    custom_stops: list[GeoPoint] = Field(default_factory=list, max_length=5)

    @model_validator(mode="after")
    def validate_bounds(self) -> "TripGenerateRequest":
        if self.max_distance_km is None and self.max_duration_minutes is None:
            raise ValueError("Veuillez définir une distance maximale et/ou un temps maximum.")
        return self


class TripGenerateJobResponse(BaseModel):
    job_id: str
    status: JobStatus
    stream_url: str


class TripGenerateJobStatusResponse(BaseModel):
    job_id: str
    status: JobStatus
    message: str
    progress: int
    trip_id: int | None = None
    error_message: str | None = None


class TripGenerationJobItemOut(BaseModel):
    job_id: str
    status: JobStatus
    message: str
    progress: int
    trip_id: int | None = None
    error_message: str | None = None
    transport_mode: TransportMode
    themes: list[str] = Field(default_factory=list)
    avoid_highways: bool = False
    avoid_tolls: bool = False
    start_label: str
    end_label: str
    max_distance_km: float | None = None
    max_duration_minutes: int | None = None
    request_payload: dict[str, Any]
    created_at: str
    started_at: str | None = None
    completed_at: str | None = None


class TripGenerationJobListResponse(BaseModel):
    data: list[TripGenerationJobItemOut]


class TripStopOut(BaseModel):
    id: int
    poi_id: int | None = None
    position: int
    name: str
    category: str
    latitude: float
    longitude: float
    ai_story: str | None = None
    suggested_duration_minutes: int
    distance_from_prev_meters: int
    duration_from_prev_seconds: int
    image_url: str | None = None
    wikipedia_url: str | None = None


class ExternalGpsLinks(BaseModel):
    gpx_download_url: str
    google_maps_url: str
    waze_url: str
    geo_uri: str
    osmand_url: str
    apple_maps_url: str


class TripListItemOut(BaseModel):
    id: int
    title: str
    summary: str | None = None
    transport_mode: TransportMode
    themes: list[str] = Field(default_factory=list)
    avoid_highways: bool = False
    avoid_tolls: bool = False
    max_passengers: int | None = None
    status: TripStatus
    source: TripSource = "generated"
    total_distance_meters: int
    total_duration_seconds: int
    start_label: str
    end_label: str
    stops_count: int
    cover_image_url: str | None = None
    is_owner: bool
    my_role: str | None = None
    my_member_status: str | None = None
    updated_at: str
    deleted_at: str | None = None
    scheduled_end_at: str | None = None
    completed_at: str | None = None


class TripListResponse(BaseModel):
    data: list[TripListItemOut]


class PastRecapStats(BaseModel):
    trips_count: int
    total_distance_meters: int
    total_duration_seconds: int


class PastRecapResponse(BaseModel):
    data: list[TripListItemOut]
    stats: PastRecapStats


class TripDetailOut(BaseModel):
    id: int
    title: str
    summary: str | None = None
    transport_mode: TransportMode
    themes: list[str] = Field(default_factory=list)
    avoid_highways: bool = False
    avoid_tolls: bool = False
    max_passengers: int | None = None
    status: TripStatus
    source: TripSource = "generated"
    total_distance_meters: int
    total_duration_seconds: int
    max_distance_meters: int
    max_duration_seconds: int | None = None
    start: GeoPoint
    end: GeoPoint
    bbox: list[float] | None = None
    route_geojson: dict[str, Any] | None = None
    scheduled_end_at: str | None = None
    completed_at: str | None = None
    deleted_at: str | None = None
    created_at: str
    updated_at: str
    llm_model_used: str | None = None
    creator: UserBriefOut
    is_owner: bool
    my_role: str | None = None
    my_member_status: str | None = None
    stops: list[TripStopOut]
    avoid_zones: list[AvoidZoneOut]
    members: list[TripMemberOut]
    external_gps_links: ExternalGpsLinks


class TripDetailResponse(BaseModel):
    data: TripDetailOut


class AvoidZoneMutationResponse(BaseModel):
    data: TripDetailOut
    avoid_zone: AvoidZoneOut


class TripUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=180)
    transport_mode: TransportMode | None = None
    car_capacity: int | None = Field(default=None, ge=1, le=9)
    status: Literal["planned", "in_progress"] | None = None
    avoid_highways: bool | None = None
    avoid_tolls: bool | None = None


class TripFromRecordingRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=180)
    summary: str | None = Field(default=None, max_length=1000)
    transport_mode: TransportMode = "car"
    car_capacity: int | None = Field(default=None, ge=1, le=9)
    avoid_highways: bool = False
    avoid_tolls: bool = False
    status: Literal["planned", "completed"] = "planned"
    coordinates: list[list[float]] = Field(..., min_length=2, max_length=20000)
    total_distance_meters: int | None = Field(default=None, ge=0)
    total_duration_seconds: int = Field(..., ge=0)
    start_label: str | None = Field(default=None, max_length=255)
    end_label: str | None = Field(default=None, max_length=255)
    stops: list[GeoPoint] = Field(default_factory=list, max_length=15)
    valhalla_response: dict[str, Any] | None = None


class ReorderStopsRequest(BaseModel):
    stop_ids: list[int] = Field(..., min_length=1)


class RerouteRequest(BaseModel):
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    remaining_stop_ids: list[int] | None = None


class RerouteResultOut(BaseModel):
    valhalla_response: dict[str, Any]
    route_geojson: dict[str, Any]
    total_distance_meters: int
    total_duration_seconds: int


class RerouteResponse(BaseModel):
    data: RerouteResultOut


class NavigationBundleOut(BaseModel):
    trip_id: int
    title: str
    transport_mode: TransportMode
    bbox: list[float] | None = None
    route_geojson: dict[str, Any] | None = None
    valhalla_response: dict[str, Any] | None = None
    stops: list[TripStopOut]
    total_distance_meters: int
    total_duration_seconds: int
    avoid_zones: list[AvoidZoneOut]
    updated_at: str


class NavigationBundleResponse(BaseModel):
    data: NavigationBundleOut


class InvitationItemOut(BaseModel):
    trip: TripListItemOut
    invited_by: UserBriefOut
    role: Literal["viewer", "traveler"]
    status: Literal["pending", "accepted", "declined", "revoked", "left"]
    created_at: str


class InvitationsListResponse(BaseModel):
    data: list[InvitationItemOut]
