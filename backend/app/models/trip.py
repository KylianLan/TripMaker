from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, Boolean, DateTime, Enum, ForeignKey, Index, Numeric, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.security import utc_now
from app.models.base import (
    Base,
    BigIntFK,
    BigIntPK,
    IntUnsigned,
    LongText,
    TinyIntUnsigned,
)

if TYPE_CHECKING:
    from app.models.trip_avoid_zone import TripAvoidZone
    from app.models.trip_member import TripMember
    from app.models.trip_stop import TripStop
    from app.models.user import User


class Trip(Base):
    __tablename__ = "trips"
    __table_args__ = (
        Index("trips_creator_status_sync_index", "creator_id", "status", "updated_at", "deleted_at"),
        Index("trips_completed_recap_index", "status", "completed_at"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    creator_id: Mapped[int] = mapped_column(
        BigIntFK, ForeignKey("users.id", ondelete="CASCADE", onupdate="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True, default=None)
    transport_mode: Mapped[str] = mapped_column(
        Enum("car", "motorcycle", "bike", name="trip_transport_mode"),
        nullable=False,
        default="car",
        server_default="car",
    )
    max_passengers: Mapped[int | None] = mapped_column(TinyIntUnsigned, nullable=True, default=None)
    themes_json: Mapped[list[str] | None] = mapped_column(JSON, nullable=True, default=None)
    avoid_highways: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")
    avoid_tolls: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")
    start_label: Mapped[str] = mapped_column(String(255), nullable=False)
    start_lat: Mapped[Decimal] = mapped_column(Numeric(10, 7), nullable=False)
    start_lng: Mapped[Decimal] = mapped_column(Numeric(10, 7), nullable=False)
    end_label: Mapped[str] = mapped_column(String(255), nullable=False)
    end_lat: Mapped[Decimal] = mapped_column(Numeric(10, 7), nullable=False)
    end_lng: Mapped[Decimal] = mapped_column(Numeric(10, 7), nullable=False)
    max_distance_meters: Mapped[int] = mapped_column(IntUnsigned, nullable=False)
    max_duration_seconds: Mapped[int | None] = mapped_column(IntUnsigned, nullable=True, default=None)
    total_distance_meters: Mapped[int] = mapped_column(IntUnsigned, nullable=False, default=0, server_default="0")
    total_duration_seconds: Mapped[int] = mapped_column(IntUnsigned, nullable=False, default=0, server_default="0")
    bbox_json: Mapped[list[float] | None] = mapped_column(JSON, nullable=True, default=None)
    route_geojson: Mapped[str | None] = mapped_column(LongText, nullable=True, default=None)
    valhalla_response: Mapped[str | None] = mapped_column(LongText, nullable=True, default=None)
    status: Mapped[str] = mapped_column(
        Enum("planned", "in_progress", "completed", "cancelled", name="trip_status"),
        nullable=False,
        default="planned",
        server_default="planned",
    )
    source: Mapped[str] = mapped_column(
        Enum("generated", "live_recorded", name="trip_source"),
        nullable=False,
        default="generated",
        server_default="generated",
    )
    scheduled_end_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, default=None)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, default=None)
    llm_model_used: Mapped[str | None] = mapped_column(String(100), nullable=True, default=None)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now, server_default=func.now()
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, default=None)

    creator: Mapped[User] = relationship(back_populates="created_trips")
    stops: Mapped[list[TripStop]] = relationship(
        back_populates="trip",
        cascade="all, delete-orphan",
        order_by="TripStop.position",
    )
    members: Mapped[list[TripMember]] = relationship(
        back_populates="trip",
        cascade="all, delete-orphan",
    )
    avoid_zones: Mapped[list[TripAvoidZone]] = relationship(
        back_populates="trip",
        cascade="all, delete-orphan",
        order_by="TripAvoidZone.id",
    )
