from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Index, Numeric, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.security import utc_now
from app.models.base import Base, BigIntFK, BigIntPK, IntUnsigned, SmallIntUnsigned

if TYPE_CHECKING:
    from app.models.poi import POI
    from app.models.trip import Trip


class TripStop(Base):
    __tablename__ = "trip_stops"
    __table_args__ = (
        Index("trip_stops_trip_position_index", "trip_id", "position"),
        Index("trip_stops_poi_id_foreign", "poi_id"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    trip_id: Mapped[int] = mapped_column(
        BigIntFK, ForeignKey("trips.id", ondelete="CASCADE", onupdate="CASCADE"), nullable=False
    )
    poi_id: Mapped[int | None] = mapped_column(
        BigIntFK, ForeignKey("pois.id", ondelete="SET NULL", onupdate="CASCADE"), nullable=True, default=None
    )
    position: Mapped[int] = mapped_column(SmallIntUnsigned, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    latitude: Mapped[Decimal] = mapped_column(Numeric(10, 7), nullable=False)
    longitude: Mapped[Decimal] = mapped_column(Numeric(10, 7), nullable=False)
    ai_story: Mapped[str | None] = mapped_column(Text, nullable=True, default=None)
    suggested_duration_minutes: Mapped[int] = mapped_column(
        SmallIntUnsigned, nullable=False, default=30, server_default="30"
    )
    distance_from_prev_meters: Mapped[int] = mapped_column(
        IntUnsigned, nullable=False, default=0, server_default="0"
    )
    duration_from_prev_seconds: Mapped[int] = mapped_column(
        IntUnsigned, nullable=False, default=0, server_default="0"
    )
    image_url: Mapped[str | None] = mapped_column(String(500), nullable=True, default=None)
    wikipedia_url: Mapped[str | None] = mapped_column(String(500), nullable=True, default=None)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now, server_default=func.now()
    )

    trip: Mapped[Trip] = relationship(back_populates="stops")
    poi: Mapped[POI | None] = relationship()
