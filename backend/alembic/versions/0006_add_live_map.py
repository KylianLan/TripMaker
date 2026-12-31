"""Add trips.source column and live_reports table for Live Map mode.

Revision ID: 0006_add_live_map
Revises: 0005_nullable_max_duration
Create Date: 2026-12-31 15:00:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mysql

revision: str = "0006_add_live_map"
down_revision: Union[str, None] = "0005_nullable_max_duration"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    id_type = sa.BigInteger().with_variant(mysql.BIGINT(unsigned=True), "mysql").with_variant(sa.Integer(), "sqlite")
    fk_type = sa.BigInteger().with_variant(mysql.BIGINT(unsigned=True), "mysql")

    op.add_column(
        "trips",
        sa.Column(
            "source",
            sa.Enum("generated", "live_recorded", name="trip_source"),
            nullable=False,
            server_default="generated",
        ),
    )

    op.create_table(
        "live_reports",
        sa.Column("id", id_type, primary_key=True, autoincrement=True),
        sa.Column(
            "user_id",
            fk_type,
            sa.ForeignKey("users.id", ondelete="CASCADE", onupdate="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "category",
            sa.Enum("slowdown", "danger", "roadworks", name="live_report_category"),
            nullable=False,
        ),
        sa.Column("latitude", sa.Numeric(10, 7), nullable=False),
        sa.Column("longitude", sa.Numeric(10, 7), nullable=False),
        sa.Column("note", sa.String(160), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "live_reports_expires_bbox_index",
        "live_reports",
        ["expires_at", "latitude", "longitude"],
    )
    op.create_index("live_reports_user_id_index", "live_reports", ["user_id"])


def downgrade() -> None:
    op.drop_index("live_reports_user_id_index", table_name="live_reports")
    op.drop_index("live_reports_expires_bbox_index", table_name="live_reports")
    op.drop_table("live_reports")

    bind = op.get_bind()
    if bind.dialect.name in ("mysql", "mariadb"):
        op.drop_column("trips", "source")
    else:
        with op.batch_alter_table("trips") as batch_op:
            batch_op.drop_column("source")
