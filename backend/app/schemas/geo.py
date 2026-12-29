from __future__ import annotations

from pydantic import BaseModel, Field


class GeoPoint(BaseModel):
    label: str = Field(..., min_length=1, max_length=255)
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)


class GeoResultListResponse(BaseModel):
    data: list[GeoPoint]


class GeoResultResponse(BaseModel):
    data: GeoPoint
