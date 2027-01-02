"""Add radar category and nullable expires_at on live_reports.

Revision ID: 0007_add_radar_live_report
Revises: 0006_add_live_map
Create Date: 2027-01-02 17:15:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0007_add_radar_live_report"
down_revision: Union[str, None] = "0006_add_live_map"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


OLD_CATEGORIES = sa.Enum("slowdown", "danger", "roadworks", name="live_report_category")
NEW_CATEGORIES = sa.Enum("slowdown", "danger", "roadworks", "radar", name="live_report_category")


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name in ("mysql", "mariadb"):
        op.alter_column(
            "live_reports",
            "category",
            existing_type=OLD_CATEGORIES,
            type_=NEW_CATEGORIES,
            nullable=False,
        )
        op.alter_column(
            "live_reports",
            "expires_at",
            existing_type=sa.DateTime(timezone=True),
            nullable=True,
        )
    else:
        with op.batch_alter_table("live_reports") as batch_op:
            batch_op.alter_column(
                "category",
                existing_type=OLD_CATEGORIES,
                type_=NEW_CATEGORIES,
                nullable=False,
            )
            batch_op.alter_column(
                "expires_at",
                existing_type=sa.DateTime(timezone=True),
                nullable=True,
            )


def downgrade() -> None:
    bind = op.get_bind()
    op.execute(sa.text("DELETE FROM live_reports WHERE category = 'radar' OR expires_at IS NULL"))
    if bind.dialect.name in ("mysql", "mariadb"):
        op.alter_column(
            "live_reports",
            "expires_at",
            existing_type=sa.DateTime(timezone=True),
            nullable=False,
        )
        op.alter_column(
            "live_reports",
            "category",
            existing_type=NEW_CATEGORIES,
            type_=OLD_CATEGORIES,
            nullable=False,
        )
    else:
        with op.batch_alter_table("live_reports") as batch_op:
            batch_op.alter_column(
                "expires_at",
                existing_type=sa.DateTime(timezone=True),
                nullable=False,
            )
            batch_op.alter_column(
                "category",
                existing_type=NEW_CATEGORIES,
                type_=OLD_CATEGORIES,
                nullable=False,
            )
