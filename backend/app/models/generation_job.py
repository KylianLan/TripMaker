from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import CHAR, JSON, DateTime, Enum, ForeignKey, Index, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.security import utc_now
from app.models.base import Base, BigIntFK


class TripGenerationJob(Base):
    __tablename__ = "trip_generation_jobs"
    __table_args__ = (
        Index("trip_generation_jobs_user_status_index", "user_id", "status"),
        Index("trip_generation_jobs_trip_id_foreign", "trip_id"),
    )

    id: Mapped[str] = mapped_column(CHAR(36), primary_key=True)
    user_id: Mapped[int] = mapped_column(
        BigIntFK, ForeignKey("users.id", ondelete="CASCADE", onupdate="CASCADE"), nullable=False
    )
    trip_id: Mapped[int | None] = mapped_column(
        BigIntFK, ForeignKey("trips.id", ondelete="SET NULL", onupdate="CASCADE"), nullable=True, default=None
    )
    status: Mapped[str] = mapped_column(
        Enum(
            "queued",
            "fetching_pois",
            "llm_selecting",
            "routing",
            "completed",
            "failed",
            name="trip_generation_job_status",
        ),
        nullable=False,
        default="queued",
        server_default="queued",
    )
    request_payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True, default=None)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, default=None)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, default=None)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
