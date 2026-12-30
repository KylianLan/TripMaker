from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.security import utc_now
from app.models.base import Base, BigIntPK, TinyIntUnsigned

if TYPE_CHECKING:
    from app.models.email_verification import EmailVerificationToken
    from app.models.token import PersonalAccessToken
    from app.models.trip import Trip


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, default=None)
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True, default=None)
    google_id: Mapped[str | None] = mapped_column(String(255), nullable=True, unique=True, default=None)
    default_car_capacity: Mapped[int] = mapped_column(TinyIntUnsigned, nullable=False, default=5, server_default="5")
    llm_provider: Mapped[str | None] = mapped_column(String(32), nullable=True, default=None)
    llm_model: Mapped[str | None] = mapped_column(String(120), nullable=True, default=None)
    llm_api_key: Mapped[str | None] = mapped_column(String(512), nullable=True, default=None)
    llm_base_url: Mapped[str | None] = mapped_column(String(255), nullable=True, default=None)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, default=None)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now, server_default=func.now()
    )

    verification_tokens: Mapped[list[EmailVerificationToken]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    access_tokens: Mapped[list[PersonalAccessToken]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    created_trips: Mapped[list[Trip]] = relationship(
        back_populates="creator", cascade="all, delete-orphan"
    )
