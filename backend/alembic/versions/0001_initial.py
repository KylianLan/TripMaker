"""Initial schema migration creating all 10 TripMaker tables.

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-29 00:00:00.000000
"""
from pathlib import Path
from typing import Sequence, Union

from alembic import op
from sqlalchemy import text

revision: str = "0001_initial"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SQL_FILE = Path(__file__).resolve().parent.parent / "sql" / "0001_initial.sql"

DROP_ORDER = [
    "trip_generation_jobs",
    "trip_avoid_zones",
    "trip_members",
    "trip_stops",
    "trips",
    "pois",
    "friendships",
    "personal_access_tokens",
    "email_verification_tokens",
    "users",
]


def _split_sql_statements(sql_text: str) -> list[str]:
    statements: list[str] = []
    current_lines: list[str] = []
    for line in sql_text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("--"):
            continue
        current_lines.append(line)
        if stripped.endswith(";"):
            stmt = "\n".join(current_lines).strip()
            if stmt.endswith(";"):
                stmt = stmt[:-1].strip()
            if stmt:
                statements.append(stmt)
            current_lines = []
    leftover = "\n".join(current_lines).strip()
    if leftover:
        statements.append(leftover)
    return statements


def upgrade() -> None:
    conn = op.get_bind()
    sql_text = SQL_FILE.read_text(encoding="utf-8")
    for statement in _split_sql_statements(sql_text):
        conn.execute(text(statement))


def downgrade() -> None:
    conn = op.get_bind()
    conn.execute(text("SET FOREIGN_KEY_CHECKS = 0"))
    for table in DROP_ORDER:
        conn.execute(text(f"DROP TABLE IF EXISTS `{table}`"))
    conn.execute(text("SET FOREIGN_KEY_CHECKS = 1"))
