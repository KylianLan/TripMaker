"""Add per-user LLM provider settings columns to users table.

Revision ID: 0004_add_user_llm_settings
Revises: 0003_add_trip_route_prefs
Create Date: 2026-12-30 23:45:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0004_add_user_llm_settings"
down_revision: Union[str, None] = "0003_add_trip_route_prefs"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("llm_provider", sa.String(length=32), nullable=True))
    op.add_column("users", sa.Column("llm_model", sa.String(length=120), nullable=True))
    op.add_column("users", sa.Column("llm_api_key", sa.String(length=512), nullable=True))
    op.add_column("users", sa.Column("llm_base_url", sa.String(length=255), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "llm_base_url")
    op.drop_column("users", "llm_api_key")
    op.drop_column("users", "llm_model")
    op.drop_column("users", "llm_provider")
