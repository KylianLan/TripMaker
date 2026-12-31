from __future__ import annotations

import json
from typing import Any

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=True,
    )

    DATABASE_URL: str = "mysql+asyncmy://tripmaker_user:password@127.0.0.1:3306/tripmaker"

    OLLAMA_BASE_URL: str = "http://127.0.0.1:11434"
    OLLAMA_MODEL: str = "qwen2.5:3b"
    OLLAMA_TIMEOUT: float = 240.0

    LLM_PROVIDER: str = "ollama"
    LLM_API_KEY: str = ""
    LLM_MODEL: str = ""
    LLM_BASE_URL: str = ""

    VALHALLA_URL: str = "https://valhalla1.openstreetmap.de"
    OSRM_CAR_URL: str = "https://routing.openstreetmap.de/routed-car"
    OSRM_BIKE_URL: str = "https://routing.openstreetmap.de/routed-bike"
    OSRM_FALLBACK_URL: str = "https://router.project-osrm.org"
    OVERPASS_URLS: list[str] = [
        "https://overpass-api.de/api/interpreter",
        "https://overpass.kumi.systems/api/interpreter",
        "https://overpass.private.coffee/api/interpreter",
    ]
    PHOTON_URL: str = "https://photon.komoot.io"

    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = "TripMaker <noreply@tripmaker.app>"
    SMTP_TLS: bool = True

    MAIL_OUTBOX_DIR: str = "storage/mail/outbox"

    FRONTEND_URL: str = "http://localhost:8080"
    PUBLIC_BASE_URL: str = "http://localhost:8000"

    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""

    PMTILES_BIN: str = "pmtiles"
    PMTILES_SOURCE_URL: str = ""

    STORAGE_DIR: str = "storage"
    SERVE_FRONTEND_DIR: str = ""

    USER_AGENT: str = "TripMaker/1.0 (+https://github.com/KylianLan/TripMaker)"

    @field_validator("OVERPASS_URLS", mode="before")
    @classmethod
    def _parse_overpass_urls(cls, value: Any) -> Any:
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return []
            if stripped.startswith("["):
                return json.loads(stripped)
            return [u.strip() for u in stripped.split(",") if u.strip()]
        return value


settings = Settings()
