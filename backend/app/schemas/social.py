from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator


class UserBriefOut(BaseModel):
    id: int
    name: str
    email: str


class FriendOut(BaseModel):
    id: int
    name: str
    email: str
    friendship_id: int
    since: str | None = None


class FriendRequestItemOut(BaseModel):
    id: int
    user: UserBriefOut
    created_at: str


class FriendsListPayload(BaseModel):
    friends: list[FriendOut]
    incoming: list[FriendRequestItemOut]
    outgoing: list[FriendRequestItemOut]


class FriendsListResponse(BaseModel):
    data: FriendsListPayload


class FriendRequestCreate(BaseModel):
    email: str | None = None
    user_id: int | None = None

    @model_validator(mode="after")
    def _check_target(self) -> FriendRequestCreate:
        if not self.email and self.user_id is None:
            raise ValueError("Veuillez fournir 'email' ou 'user_id'.")
        return self


class FriendRequestResponse(BaseModel):
    id: int
    status: Literal["pending", "accepted", "declined"]
    user: UserBriefOut
    message: str


class TripMemberOut(BaseModel):
    user: UserBriefOut
    role: Literal["viewer", "traveler"]
    status: Literal["pending", "accepted", "declined", "revoked", "left"]
    responded_at: str | None = None


class ShareOrInviteRequest(BaseModel):
    friend_user_id: int = Field(..., gt=0)


class MemberActionResponse(BaseModel):
    trip_id: int
    user_id: int
    role: Literal["viewer", "traveler"]
    status: Literal["pending", "accepted", "declined", "revoked", "left"]
    responded_at: str | None = None
