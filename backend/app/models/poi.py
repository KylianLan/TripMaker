from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    DateTime,
    Enum,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.security import utc_now
from app.models.base import Base, BigIntFK, BigIntPK


class POI(Base):
    __tablename__ = "pois"
    __table_args__ = (
        UniqueConstraint("osm_type", "osm_id", name="pois_osm_type_osm_id_unique"),
        Index("pois_lat_lng_index", "latitude", "longitude"),
        Index("pois_category_index", "category"),
        Index("pois_cached_at_index", "cached_at"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    osm_type: Mapped[str] = mapped_column(
        Enum("node", "way", "relation", name="poi_osm_type"),
        nullable=False,
    )
    osm_id: Mapped[int] = mapped_column(BigIntFK, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    latitude: Mapped[Decimal] = mapped_column(Numeric(10, 7), nullable=False)
    longitude: Mapped[Decimal] = mapped_column(Numeric(10, 7), nullable=False)
    short_description: Mapped[str | None] = mapped_column(Text, nullable=True, default=None)
    wikipedia_url: Mapped[str | None] = mapped_column(String(500), nullable=True, default=None)
    image_url: Mapped[str | None] = mapped_column(String(500), nullable=True, default=None)
    osm_tags: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True, default=None)
    source: Mapped[str] = mapped_column(
        Enum("overpass", "photon", name="poi_source"),
        nullable=False,
        default="overpass",
        server_default="overpass",
    )
    cached_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now, server_default=func.now()
    )
