"""Add optional themes_json column to trips table.

Revision ID: 0002_add_trip_themes
Revises: 0001_initial
Create Date: 2026-12-30 20:55:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0002_add_trip_themes"
down_revision: Union[str, None] = "0001_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("trips", sa.Column("themes_json", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("trips", "themes_json")
