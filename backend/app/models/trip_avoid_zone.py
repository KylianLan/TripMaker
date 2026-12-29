from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, DateTime, Enum, ForeignKey, Index, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.security import utc_now
from app.models.base import Base, BigIntFK, BigIntPK

if TYPE_CHECKING:
    from app.models.trip import Trip
    from app.models.user import User


class TripAvoidZone(Base):
    __tablename__ = "trip_avoid_zones"
    __table_args__ = (
        Index("trip_avoid_zones_trip_id_foreign", "trip_id"),
        Index("trip_avoid_zones_created_by_foreign", "created_by"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    trip_id: Mapped[int] = mapped_column(
        BigIntFK, ForeignKey("trips.id", ondelete="CASCADE", onupdate="CASCADE"), nullable=False
    )
    created_by: Mapped[int | None] = mapped_column(
        BigIntFK, ForeignKey("users.id", ondelete="SET NULL", onupdate="CASCADE"), nullable=True, default=None
    )
    label: Mapped[str | None] = mapped_column(String(150), nullable=True, default=None)
    reason_category: Mapped[str] = mapped_column(
        Enum("danger", "roadworks", "weather", "traffic", "other", name="avoid_zone_reason_category"),
        nullable=False,
        default="other",
        server_default="other",
    )
    reason_details: Mapped[str | None] = mapped_column(String(500), nullable=True, default=None)
    polygon_geojson: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now, server_default=func.now()
    )

    trip: Mapped[Trip] = relationship(back_populates="avoid_zones")
    creator: Mapped[User | None] = relationship(foreign_keys=[created_by])
