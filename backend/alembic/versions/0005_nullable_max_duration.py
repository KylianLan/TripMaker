"""Allow nullable max_duration_seconds on trips table.

Revision ID: 0005_nullable_max_duration
Revises: 0004_add_user_llm_settings
Create Date: 2026-12-31 00:10:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mysql

revision: str = "0005_nullable_max_duration"
down_revision: Union[str, None] = "0004_add_user_llm_settings"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name in ("mysql", "mariadb"):
        op.alter_column(
            "trips",
            "max_duration_seconds",
            existing_type=mysql.INTEGER(unsigned=True),
            nullable=True,
        )
    else:
        with op.batch_alter_table("trips") as batch_op:
            batch_op.alter_column("max_duration_seconds", existing_type=sa.Integer(), nullable=True)


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name in ("mysql", "mariadb"):
        op.alter_column(
            "trips",
            "max_duration_seconds",
            existing_type=mysql.INTEGER(unsigned=True),
            nullable=False,
        )
    else:
        with op.batch_alter_table("trips") as batch_op:
            batch_op.alter_column("max_duration_seconds", existing_type=sa.Integer(), nullable=False)
