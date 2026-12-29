from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Enum, ForeignKey, Index, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.security import utc_now
from app.models.base import Base, BigIntFK

if TYPE_CHECKING:
    from app.models.trip import Trip
    from app.models.user import User


class TripMember(Base):
    __tablename__ = "trip_members"
    __table_args__ = (
        Index("trip_members_user_status_index", "user_id", "status"),
        Index("trip_members_invited_by_foreign", "invited_by"),
    )

    trip_id: Mapped[int] = mapped_column(
        BigIntFK, ForeignKey("trips.id", ondelete="CASCADE", onupdate="CASCADE"), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(
        BigIntFK, ForeignKey("users.id", ondelete="CASCADE", onupdate="CASCADE"), primary_key=True
    )
    invited_by: Mapped[int] = mapped_column(
        BigIntFK, ForeignKey("users.id", ondelete="CASCADE", onupdate="CASCADE"), nullable=False
    )
    role: Mapped[str] = mapped_column(
        Enum("viewer", "traveler", name="trip_member_role"),
        nullable=False,
        default="viewer",
        server_default="viewer",
    )
    status: Mapped[str] = mapped_column(
        Enum("pending", "accepted", "declined", "revoked", "left", name="trip_member_status"),
        nullable=False,
        default="pending",
        server_default="pending",
    )
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, default=None)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now, server_default=func.now()
    )

    trip: Mapped[Trip] = relationship(back_populates="members")
    user: Mapped[User] = relationship(foreign_keys=[user_id])
    inviter: Mapped[User] = relationship(foreign_keys=[invited_by])
