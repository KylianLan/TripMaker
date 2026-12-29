from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_db, get_verified_user
from app.api.v1.endpoints.friends import are_friends
from app.api.v1.endpoints.trips import (
    assert_trip_owner,
    count_active_travelers,
    get_member_for_user,
    load_trip_full,
    serialize_trip_list_item,
)
from app.core.security import to_utc_iso, utc_now
from app.models.trip import Trip
from app.models.trip_member import TripMember
from app.models.user import User
from app.schemas.social import MemberActionResponse, ShareOrInviteRequest, UserBriefOut
from app.schemas.trip import InvitationItemOut, InvitationsListResponse

router = APIRouter(tags=["Invitations & Sharing"])


@router.get("/invitations", response_model=InvitationsListResponse)
async def list_my_invitations(
    user: User = Depends(get_verified_user),
    db: AsyncSession = Depends(get_db),
) -> InvitationsListResponse:
    stmt = (
        select(TripMember)
        .options(
            selectinload(TripMember.inviter),
            selectinload(TripMember.trip).selectinload(Trip.stops),
            selectinload(TripMember.trip).selectinload(Trip.members),
        )
        .join(Trip, Trip.id == TripMember.trip_id)
        .where(
            TripMember.user_id == user.id,
            TripMember.role == "traveler",
            TripMember.status == "pending",
            Trip.deleted_at.is_(None),
            Trip.status.in_(["planned", "in_progress"]),
        )
        .order_by(TripMember.created_at.desc())
    )
    members = (await db.execute(stmt)).scalars().unique().all()
    items = [
        InvitationItemOut(
            trip=serialize_trip_list_item(m.trip, user.id),
            invited_by=UserBriefOut(id=m.inviter.id, name=m.inviter.name, email=m.inviter.email),
            role=m.role,  # type: ignore[arg-type]
            status=m.status,  # type: ignore[arg-type]
            created_at=to_utc_iso(m.created_at) or "",
        )
        for m in members
    ]
    return InvitationsListResponse(data=items)


@router.post("/trips/{trip_id}/share", response_model=MemberActionResponse, status_code=status.HTTP_201_CREATED)
async def share_trip(
    trip_id: int,
    payload: ShareOrInviteRequest,
    user: User = Depends(get_verified_user),
    db: AsyncSession = Depends(get_db),
) -> MemberActionResponse:
    trip = assert_trip_owner(await load_trip_full(db, trip_id), user.id)
    friend_id = payload.friend_user_id
    if friend_id == user.id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Vous êtes déjà propriétaire de ce voyage.",
        )
    if not await are_friends(db, user.id, friend_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Vous ne pouvez partager un voyage qu'avec vos amis acceptés.",
        )

    now = utc_now()
    member = get_member_for_user(trip, friend_id)
    if member is not None:
        member.role = "viewer"
        member.status = "accepted"
        member.invited_by = user.id
        member.responded_at = now
        member.updated_at = now
    else:
        member = TripMember(
            trip_id=trip.id,
            user_id=friend_id,
            invited_by=user.id,
            role="viewer",
            status="accepted",
            responded_at=now,
        )
        db.add(member)

    trip.updated_at = now
    await db.commit()
    return MemberActionResponse(
        trip_id=trip.id,
        user_id=friend_id,
        role="viewer",
        status="accepted",
        responded_at=to_utc_iso(now),
    )


@router.delete("/trips/{trip_id}/members/{member_user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_trip_member(
    trip_id: int,
    member_user_id: int,
    user: User = Depends(get_verified_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    trip = assert_trip_owner(await load_trip_full(db, trip_id), user.id)
    member = get_member_for_user(trip, member_user_id)
    if member is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Membre introuvable sur ce voyage.")

    now = utc_now()
    member.status = "revoked"
    member.responded_at = now
    member.updated_at = now
    trip.updated_at = now
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/trips/{trip_id}/invitations", response_model=MemberActionResponse, status_code=status.HTTP_201_CREATED)
async def invite_friend_to_trip(
    trip_id: int,
    payload: ShareOrInviteRequest,
    user: User = Depends(get_verified_user),
    db: AsyncSession = Depends(get_db),
) -> MemberActionResponse:
    trip = assert_trip_owner(await load_trip_full(db, trip_id), user.id)
    friend_id = payload.friend_user_id
    if friend_id == user.id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Vous êtes déjà le créateur de ce voyage.",
        )
    if not await are_friends(db, user.id, friend_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Vous ne pouvez inviter à voyager que vos amis acceptés.",
        )

    existing = get_member_for_user(trip, friend_id)
    already_counting = (
        existing is not None and existing.role == "traveler" and existing.status in ("accepted", "pending")
    )
    if not already_counting:
        current_travelers = await count_active_travelers(db, trip.id)
        if trip.max_passengers is not None and current_travelers >= trip.max_passengers:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Capacité maximale atteinte ({trip.max_passengers} personnes pour ce véhicule).",
            )

    now = utc_now()
    if existing is not None:
        existing.role = "traveler"
        existing.status = "pending"
        existing.invited_by = user.id
        existing.responded_at = None
        existing.updated_at = now
    else:
        existing = TripMember(
            trip_id=trip.id,
            user_id=friend_id,
            invited_by=user.id,
            role="traveler",
            status="pending",
            responded_at=None,
        )
        db.add(existing)

    trip.updated_at = now
    await db.commit()
    return MemberActionResponse(
        trip_id=trip.id,
        user_id=friend_id,
        role="traveler",
        status="pending",
        responded_at=None,
    )


@router.post("/trips/{trip_id}/invitations/accept", response_model=MemberActionResponse)
async def accept_trip_invitation(
    trip_id: int,
    user: User = Depends(get_verified_user),
    db: AsyncSession = Depends(get_db),
) -> MemberActionResponse:
    trip = await load_trip_full(db, trip_id)
    if trip is None or trip.deleted_at is not None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Voyage introuvable.")
    member = get_member_for_user(trip, user.id)
    if member is None or member.role != "traveler" or member.status != "pending":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Aucune invitation en attente.")

    now = utc_now()
    member.status = "accepted"
    member.responded_at = now
    member.updated_at = now
    trip.updated_at = now
    await db.commit()
    return MemberActionResponse(
        trip_id=trip.id,
        user_id=user.id,
        role="traveler",
        status="accepted",
        responded_at=to_utc_iso(now),
    )


@router.post("/trips/{trip_id}/invitations/decline", response_model=MemberActionResponse)
async def decline_trip_invitation(
    trip_id: int,
    user: User = Depends(get_verified_user),
    db: AsyncSession = Depends(get_db),
) -> MemberActionResponse:
    trip = await load_trip_full(db, trip_id)
    if trip is None or trip.deleted_at is not None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Voyage introuvable.")
    member = get_member_for_user(trip, user.id)
    if member is None or member.role != "traveler" or member.status != "pending":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Aucune invitation en attente.")

    now = utc_now()
    member.status = "declined"
    member.responded_at = now
    member.updated_at = now
    trip.updated_at = now
    await db.commit()
    return MemberActionResponse(
        trip_id=trip.id,
        user_id=user.id,
        role="traveler",
        status="declined",
        responded_at=to_utc_iso(now),
    )
