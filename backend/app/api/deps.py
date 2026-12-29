from __future__ import annotations

from collections.abc import AsyncGenerator

from fastapi import Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import app.core.database as db_module
from app.core.security import ensure_utc, hash_token, utc_now
from app.models.token import PersonalAccessToken
from app.models.user import User


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with db_module.SessionLocal() as session:
        yield session


def _extract_raw_token(request: Request, token_query: str | None) -> str | None:
    auth_header = request.headers.get("Authorization") or ""
    if auth_header.lower().startswith("bearer "):
        raw = auth_header[7:].strip()
        if raw:
            return raw
    if token_query and token_query.strip():
        return token_query.strip()
    return None


async def get_current_token_and_user(
    request: Request,
    token: str | None = Query(default=None, include_in_schema=False),
    db: AsyncSession = Depends(get_db),
) -> tuple[PersonalAccessToken, User]:
    raw_token = _extract_raw_token(request, token)
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Jeton d'authentification manquant.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token_hash = hash_token(raw_token)
    stmt = (
        select(PersonalAccessToken, User)
        .join(User, User.id == PersonalAccessToken.user_id)
        .where(PersonalAccessToken.token_hash == token_hash)
    )
    row = (await db.execute(stmt)).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Jeton d'authentification invalide.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    pat, user = row
    now = utc_now()
    if pat.expires_at is not None and ensure_utc(pat.expires_at) <= now:
        await db.delete(pat)
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Jeton d'authentification expiré.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    pat.last_used_at = now
    await db.commit()
    return pat, user


async def get_current_user(
    pair: tuple[PersonalAccessToken, User] = Depends(get_current_token_and_user),
) -> User:
    return pair[1]


async def get_verified_user(
    user: User = Depends(get_current_user),
) -> User:
    if user.email_verified_at is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Adresse e-mail non vérifiée.",
        )
    return user
