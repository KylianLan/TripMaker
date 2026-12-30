"""Add avoid_highways and avoid_tolls columns to trips table.

Revision ID: 0003_add_trip_route_prefs
Revises: 0002_add_trip_themes
Create Date: 2026-12-30 22:30:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003_add_trip_route_prefs"
down_revision: Union[str, None] = "0002_add_trip_themes"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "trips",
        sa.Column("avoid_highways", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "trips",
        sa.Column("avoid_tolls", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column("trips", "avoid_tolls")
    op.drop_column("trips", "avoid_highways")
