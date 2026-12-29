from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

ReasonCategory = Literal["danger", "roadworks", "weather", "traffic", "other"]


class AvoidZoneBase(BaseModel):
    label: str | None = Field(default=None, max_length=150)
    reason_category: ReasonCategory = "other"
    reason_details: str | None = Field(default=None, max_length=500)
    polygon_geojson: dict[str, Any]


class AvoidZoneCreate(AvoidZoneBase):
    pass


class AvoidZoneUpdate(BaseModel):
    label: str | None = Field(default=None, max_length=150)
    reason_category: ReasonCategory | None = None
    reason_details: str | None = Field(default=None, max_length=500)
    polygon_geojson: dict[str, Any] | None = None


class AvoidZoneOut(BaseModel):
    id: int
    trip_id: int
    created_by: int | None = None
    label: str | None = None
    reason_category: ReasonCategory
    reason_details: str | None = None
    polygon_geojson: dict[str, Any]
    created_at: str
    updated_at: str
