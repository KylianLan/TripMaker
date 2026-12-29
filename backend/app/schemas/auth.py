from __future__ import annotations

from pydantic import BaseModel, EmailStr, Field


class RegisterRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    default_car_capacity: int = Field(default=5, ge=1, le=9)


class RegisterUserOut(BaseModel):
    id: int
    name: str
    email: str
    email_verified: bool = False


class RegisterResponse(BaseModel):
    message: str
    user: RegisterUserOut


class VerifyEmailRequest(BaseModel):
    token: str = Field(..., min_length=1)


class ResendVerificationRequest(BaseModel):
    email: EmailStr


class MessageResponse(BaseModel):
    message: str


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1)
    device_name: str = Field(default="App", min_length=1, max_length=255)


class LoginUserOut(BaseModel):
    id: int
    name: str
    email: str
    default_car_capacity: int
    email_verified: bool


class LoginResponse(BaseModel):
    token: str
    user: LoginUserOut


class UserProfileOut(BaseModel):
    id: int
    name: str
    email: str
    default_car_capacity: int
    email_verified: bool
    google_linked: bool
    created_at: str


class UpdateProfileRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    default_car_capacity: int | None = Field(default=None, ge=1, le=9)


class AuthConfigResponse(BaseModel):
    google_enabled: bool
    google_client_id: str | None = None


class GoogleLoginRequest(BaseModel):
    id_token: str = Field(..., min_length=1)
    device_name: str = Field(default="App", min_length=1, max_length=255)
