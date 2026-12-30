from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, EmailStr, Field

LlmProvider = Literal["ollama", "gemini", "grok", "groq", "openai", "custom"]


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
    llm_provider: str = "ollama"
    llm_model: str | None = None
    llm_base_url: str | None = None
    has_llm_api_key: bool = False
    llm_api_key_hint: str | None = None
    created_at: str


class UpdateProfileRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    default_car_capacity: int | None = Field(default=None, ge=1, le=9)
    llm_provider: LlmProvider | None = None
    llm_model: str | None = Field(default=None, max_length=120)
    llm_api_key: str | None = Field(default=None, max_length=512)
    llm_base_url: str | None = Field(default=None, max_length=255)


class AuthConfigResponse(BaseModel):
    google_enabled: bool
    google_client_id: str | None = None


class GoogleLoginRequest(BaseModel):
    id_token: str = Field(..., min_length=1)
    device_name: str = Field(default="App", min_length=1, max_length=255)
