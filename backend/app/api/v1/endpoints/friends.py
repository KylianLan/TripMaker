from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_db, get_verified_user
from app.core.security import to_utc_iso, utc_now
from app.models.friendship import Friendship
from app.models.user import User
from app.schemas.social import (
    FriendOut,
    FriendRequestCreate,
    FriendRequestItemOut,
    FriendRequestResponse,
    FriendsListPayload,
    FriendsListResponse,
    UserBriefOut,
)

router = APIRouter(prefix="/friends", tags=["Friends"])


async def are_friends(db: AsyncSession, user_a_id: int, user_b_id: int) -> bool:
    stmt = select(Friendship).where(
        Friendship.status == "accepted",
        or_(
            and_(Friendship.requester_id == user_a_id, Friendship.addressee_id == user_b_id),
            and_(Friendship.requester_id == user_b_id, Friendship.addressee_id == user_a_id),
        ),
    )
    return (await db.execute(stmt)).scalar_one_or_none() is not None


def _brief(u: User) -> UserBriefOut:
    return UserBriefOut(id=u.id, name=u.name, email=u.email)


@router.get("", response_model=FriendsListResponse)
async def list_friends(
    user: User = Depends(get_verified_user),
    db: AsyncSession = Depends(get_db),
) -> FriendsListResponse:
    stmt = (
        select(Friendship)
        .options(selectinload(Friendship.requester), selectinload(Friendship.addressee))
        .where(or_(Friendship.requester_id == user.id, Friendship.addressee_id == user.id))
        .order_by(Friendship.updated_at.desc())
    )
    rows = (await db.execute(stmt)).scalars().all()

    friends: list[FriendOut] = []
    incoming: list[FriendRequestItemOut] = []
    outgoing: list[FriendRequestItemOut] = []

    for f in rows:
        other = f.addressee if f.requester_id == user.id else f.requester
        if f.status == "accepted":
            friends.append(
                FriendOut(
                    id=other.id,
                    name=other.name,
                    email=other.email,
                    friendship_id=f.id,
                    since=to_utc_iso(f.responded_at or f.updated_at),
                )
            )
        elif f.status == "pending":
            if f.addressee_id == user.id:
                incoming.append(
                    FriendRequestItemOut(
                        id=f.id,
                        user=_brief(f.requester),
                        created_at=to_utc_iso(f.created_at) or "",
                    )
                )
            else:
                outgoing.append(
                    FriendRequestItemOut(
                        id=f.id,
                        user=_brief(f.addressee),
                        created_at=to_utc_iso(f.created_at) or "",
                    )
                )

    return FriendsListResponse(
        data=FriendsListPayload(friends=friends, incoming=incoming, outgoing=outgoing)
    )


@router.post("/requests", response_model=FriendRequestResponse, status_code=status.HTTP_201_CREATED)
async def send_friend_request(
    payload: FriendRequestCreate,
    user: User = Depends(get_verified_user),
    db: AsyncSession = Depends(get_db),
) -> FriendRequestResponse:
    if payload.user_id is not None:
        target = (await db.execute(select(User).where(User.id == payload.user_id))).scalar_one_or_none()
    else:
        email = (payload.email or "").strip().lower()
        target = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()

    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Utilisateur introuvable.")
    if target.id == user.id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Vous ne pouvez pas vous envoyer une demande d'ami à vous-même.",
        )

    stmt = select(Friendship).where(
        or_(
            and_(Friendship.requester_id == user.id, Friendship.addressee_id == target.id),
            and_(Friendship.requester_id == target.id, Friendship.addressee_id == user.id),
        )
    )
    existing = (await db.execute(stmt)).scalar_one_or_none()
    now = utc_now()

    if existing is not None:
        if existing.status == "accepted":
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Vous êtes déjà amis.")
        if existing.status == "pending":
            if existing.requester_id == user.id:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Une demande d'ami est déjà en attente.",
                )
            # Reverse pending request -> auto-accept!
            existing.status = "accepted"
            existing.responded_at = now
            await db.commit()
            return FriendRequestResponse(
                id=existing.id,
                status="accepted",
                user=_brief(target),
                message="Demande réciproque détectée : vous êtes maintenant amis !",
            )
        # Previously declined -> reopen as pending from current user
        existing.requester_id = user.id
        existing.addressee_id = target.id
        existing.status = "pending"
        existing.responded_at = None
        existing.updated_at = now
        await db.commit()
        return FriendRequestResponse(
            id=existing.id,
            status="pending",
            user=_brief(target),
            message="Demande d'ami envoyée.",
        )

    friendship = Friendship(requester_id=user.id, addressee_id=target.id, status="pending")
    db.add(friendship)
    await db.commit()
    await db.refresh(friendship)
    return FriendRequestResponse(
        id=friendship.id,
        status="pending",
        user=_brief(target),
        message="Demande d'ami envoyée.",
    )


@router.post("/requests/{req_id}/accept", response_model=FriendRequestResponse)
async def accept_friend_request(
    req_id: int,
    user: User = Depends(get_verified_user),
    db: AsyncSession = Depends(get_db),
) -> FriendRequestResponse:
    stmt = select(Friendship).options(selectinload(Friendship.requester)).where(Friendship.id == req_id)
    friendship = (await db.execute(stmt)).scalar_one_or_none()
    if friendship is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Demande d'ami introuvable.")
    if friendship.addressee_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Seul le destinataire peut accepter cette demande.",
        )
    if friendship.status != "pending":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Cette demande n'est plus en attente.")

    friendship.status = "accepted"
    friendship.responded_at = utc_now()
    await db.commit()
    return FriendRequestResponse(
        id=friendship.id,
        status="accepted",
        user=_brief(friendship.requester),
        message="Demande d'ami acceptée.",
    )


@router.post("/requests/{req_id}/decline", response_model=FriendRequestResponse)
async def decline_friend_request(
    req_id: int,
    user: User = Depends(get_verified_user),
    db: AsyncSession = Depends(get_db),
) -> FriendRequestResponse:
    stmt = select(Friendship).options(selectinload(Friendship.requester)).where(Friendship.id == req_id)
    friendship = (await db.execute(stmt)).scalar_one_or_none()
    if friendship is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Demande d'ami introuvable.")
    if friendship.addressee_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Seul le destinataire peut refuser cette demande.",
        )
    if friendship.status != "pending":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Cette demande n'est plus en attente.")

    friendship.status = "declined"
    friendship.responded_at = utc_now()
    await db.commit()
    return FriendRequestResponse(
        id=friendship.id,
        status="declined",
        user=_brief(friendship.requester),
        message="Demande d'ami refusée.",
    )


@router.delete("/{friend_user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_friend(
    friend_user_id: int,
    user: User = Depends(get_verified_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    stmt = select(Friendship).where(
        or_(
            and_(Friendship.requester_id == user.id, Friendship.addressee_id == friend_user_id),
            and_(Friendship.requester_id == friend_user_id, Friendship.addressee_id == user.id),
        )
    )
    friendship = (await db.execute(stmt)).scalar_one_or_none()
    if friendship is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Relation d'amitié introuvable.")
    await db.delete(friendship)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
