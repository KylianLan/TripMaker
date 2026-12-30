from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

import app.core.database as db_module
from app.core.config import settings
from app.main import app
from app.models import Base
from app.services.valhalla_service import ValhallaRouteResult


def make_fake_route(
    waypoints: list[tuple[float, float]],
    transport_mode: str,
    avoid_polygons=None,
    shaping_points=None,
    themes=None,
    avoid_highways: bool = False,
    avoid_tolls: bool = False,
) -> ValhallaRouteResult:
    coords = [[lng, lat] for lat, lng in waypoints]
    n_legs = max(1, len(waypoints) - 1)
    leg_dists = [15000] * n_legs
    leg_durs = [1200] * n_legs
    return ValhallaRouteResult(
        raw_response={
            "trip": {
                "legs": [{"summary": {"length": 15.0, "time": 1200}, "shape": ""} for _ in range(n_legs)],
                "summary": {"length": 15.0 * n_legs, "time": 1200 * n_legs},
            }
        },
        route_geojson={"type": "LineString", "coordinates": coords},
        bbox=[
            min(c[0] for c in coords),
            min(c[1] for c in coords),
            max(c[0] for c in coords),
            max(c[1] for c in coords),
        ],
        total_distance_meters=sum(leg_dists),
        total_duration_seconds=sum(leg_durs),
        leg_distances_meters=leg_dists,
        leg_durations_seconds=leg_durs,
    )


@pytest_asyncio.fixture
async def test_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    outbox = tmp_path / "outbox"
    storage = tmp_path / "storage"
    outbox.mkdir(parents=True, exist_ok=True)
    storage.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(settings, "MAIL_OUTBOX_DIR", str(outbox))
    monkeypatch.setattr(settings, "STORAGE_DIR", str(storage))
    monkeypatch.setattr(settings, "SMTP_HOST", "")

    db_file = tmp_path / "test.db"
    engine, _ = db_module.configure_database(f"sqlite+aiosqlite:///{db_file}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield {"client": client, "outbox": outbox, "storage": storage, "engine": engine}

    await engine.dispose()


def extract_latest_verification_token(outbox: Path, email_addr: str) -> str:
    import email as email_lib

    safe_part = re.sub(r"[^a-zA-Z0-9_.-]+", "_", email_addr)
    files = sorted(outbox.glob(f"*{safe_part}.eml"))
    assert files, f"No outbox email found for {email_addr}"
    msg = email_lib.message_from_string(files[-1].read_text(encoding="utf-8"))
    content = msg.get_payload(decode=True).decode("utf-8")
    match = re.search(r"verify-email\?token=([A-Za-z0-9_\-]+)", content)
    assert match, f"Verification token not found in email:\n{content}"
    return match.group(1)


async def register_verify_login(
    client: AsyncClient,
    outbox: Path,
    name: str,
    email: str,
    password: str = "Password123!",
    car_capacity: int = 5,
) -> dict[str, Any]:
    r = await client.post(
        "/api/v1/auth/register",
        json={
            "name": name,
            "email": email,
            "password": password,
            "default_car_capacity": car_capacity,
        },
    )
    assert r.status_code == 201, r.text
    token_verif = extract_latest_verification_token(outbox, email)
    rv = await client.post("/api/v1/auth/verify-email", json={"token": token_verif})
    assert rv.status_code == 200, rv.text
    rl = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password, "device_name": "pytest"},
    )
    assert rl.status_code == 200, rl.text
    data = rl.json()
    return {
        "token": data["token"],
        "user": data["user"],
        "headers": {"Authorization": f"Bearer {data['token']}"},
    }
