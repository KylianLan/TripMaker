from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest

from app.core.security import to_utc_iso, utc_now
from tests.integration.conftest import make_fake_route, register_verify_login


@pytest.mark.asyncio
async def test_live_route_with_waypoints_and_prefs(test_env, monkeypatch: pytest.MonkeyPatch):
    client = test_env["client"]
    outbox = test_env["outbox"]
    alice = await register_verify_login(client, outbox, "Alice", "alice.live@example.com")

    calls: list[dict[str, Any]] = []

    async def fake_compute_route(
        waypoints,
        transport_mode,
        avoid_polygons=None,
        shaping_points=None,
        themes=None,
        avoid_highways=False,
        avoid_tolls=False,
    ):
        calls.append(
            {
                "waypoints": waypoints,
                "transport_mode": transport_mode,
                "avoid_highways": avoid_highways,
                "avoid_tolls": avoid_tolls,
            }
        )
        return make_fake_route(
            waypoints,
            transport_mode,
            avoid_polygons=avoid_polygons,
            shaping_points=shaping_points,
            themes=themes,
            avoid_highways=avoid_highways,
            avoid_tolls=avoid_tolls,
        )

    monkeypatch.setattr("app.api.v1.endpoints.live.compute_route", fake_compute_route)

    # Motorcycle with 1 intermediate waypoint and avoid options enabled
    resp = await client.post(
        "/api/v1/live/route",
        headers=alice["headers"],
        json={
            "origin": {"label": "Clermont-Ferrand", "latitude": 45.777, "longitude": 3.087},
            "waypoints": [{"label": "Royat", "latitude": 45.765, "longitude": 3.050}],
            "destination": {"label": "Puy de Dôme", "latitude": 45.772, "longitude": 2.964},
            "transport_mode": "motorcycle",
            "avoid_highways": True,
            "avoid_tolls": True,
        },
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    assert data["route_geojson"]["type"] == "LineString"
    assert len(data["stops"]) == 1
    assert data["stops"][0]["name"] == "Royat"
    assert data["stops"][0]["id"] < 0
    assert data["total_distance_meters"] == 30000
    assert len(calls) == 1
    assert len(calls[0]["waypoints"]) == 3
    assert calls[0]["transport_mode"] == "motorcycle"
    assert calls[0]["avoid_highways"] is True
    assert calls[0]["avoid_tolls"] is True

    # Bike mode must force avoid_highways and avoid_tolls to False
    resp_bike = await client.post(
        "/api/v1/live/route",
        headers=alice["headers"],
        json={
            "origin": {"label": "Départ", "latitude": 45.777, "longitude": 3.087},
            "destination": {"label": "Arrivée", "latitude": 45.79, "longitude": 3.12},
            "transport_mode": "bike",
            "avoid_highways": True,
            "avoid_tolls": True,
        },
    )
    assert resp_bike.status_code == 200, resp_bike.text
    assert calls[1]["transport_mode"] == "bike"
    assert calls[1]["avoid_highways"] is False
    assert calls[1]["avoid_tolls"] is False


@pytest.mark.asyncio
async def test_create_trip_from_recording_planned_and_completed(test_env):
    client = test_env["client"]
    outbox = test_env["outbox"]
    alice = await register_verify_login(client, outbox, "Alice", "alice.rec@example.com")

    # Save recorded ride as planned (default) -> visible immediately in GET /api/v1/trips
    resp = await client.post(
        "/api/v1/trips/from-recording",
        headers=alice["headers"],
        json={
            "title": "Sortie Puys en direct",
            "transport_mode": "motorcycle",
            "avoid_highways": True,
            "avoid_tolls": True,
            "status": "planned",
            "coordinates": [
                [3.087, 45.777],
                [3.050, 45.765],
                [2.964, 45.772],
            ],
            "total_duration_seconds": 1800,
            "start_label": "Clermont-Ferrand",
            "end_label": "Puy de Dôme",
            "stops": [{"label": "Col de Ceyssat", "latitude": 45.765, "longitude": 2.950}],
        },
    )
    assert resp.status_code == 201, resp.text
    trip = resp.json()["data"]
    assert trip["source"] == "live_recorded"
    assert trip["status"] == "planned"
    assert trip["completed_at"] is None
    assert trip["total_distance_meters"] > 0
    assert trip["bbox"] is not None
    assert len(trip["stops"]) == 1

    # Listed immediately in active trips
    list_resp = await client.get("/api/v1/trips", headers=alice["headers"])
    assert list_resp.status_code == 200, list_resp.text
    ids = [t["id"] for t in list_resp.json()["data"]]
    assert trip["id"] in ids
    matched = next(t for t in list_resp.json()["data"] if t["id"] == trip["id"])
    assert matched["source"] == "live_recorded"

    # GPX export works
    gpx_resp = await client.get(f"/api/v1/trips/{trip['id']}/export/gpx", headers=alice["headers"])
    assert gpx_resp.status_code == 200, gpx_resp.text
    assert "<trkpt" in gpx_resp.text

    # Save directly archived (completed) -> absent from active trips list
    resp_completed = await client.post(
        "/api/v1/trips/from-recording",
        headers=alice["headers"],
        json={
            "title": "Trajet archivé",
            "transport_mode": "car",
            "status": "completed",
            "coordinates": [
                [3.087, 45.777],
                [3.120, 45.790],
            ],
            "total_duration_seconds": 600,
        },
    )
    assert resp_completed.status_code == 201, resp_completed.text
    archived = resp_completed.json()["data"]
    assert archived["status"] == "completed"
    assert archived["completed_at"] is not None
    assert archived["source"] == "live_recorded"

    list_resp_after = await client.get("/api/v1/trips", headers=alice["headers"])
    assert archived["id"] not in [t["id"] for t in list_resp_after.json()["data"]]


@pytest.mark.asyncio
async def test_live_reports_visibility_bbox_expiration_and_permissions(test_env):
    client = test_env["client"]
    outbox = test_env["outbox"]
    alice = await register_verify_login(client, outbox, "Alice", "alice.rep@example.com")
    bob = await register_verify_login(client, outbox, "Bob", "bob.rep@example.com")

    # Alice posts a danger report
    create_resp = await client.post(
        "/api/v1/live/reports",
        headers=alice["headers"],
        json={
            "category": "danger",
            "latitude": 45.777,
            "longitude": 3.087,
            "note": "Gravillons en sortie de virage",
        },
    )
    assert create_resp.status_code == 201, create_resp.text
    created = create_resp.json()["data"]
    assert created["is_mine"] is True
    assert created["author_name"] == "Alice"
    assert created["category"] == "danger"
    assert created["note"] == "Gravillons en sortie de virage"

    # Bob (not even a friend) sees it inside matching bbox
    bob_in_bbox = await client.get(
        "/api/v1/live/reports",
        headers=bob["headers"],
        params={"min_lat": 45.7, "min_lng": 3.0, "max_lat": 45.8, "max_lng": 3.2},
    )
    assert bob_in_bbox.status_code == 200, bob_in_bbox.text
    items = bob_in_bbox.json()["data"]
    assert len(items) == 1
    assert items[0]["id"] == created["id"]
    assert items[0]["is_mine"] is False
    assert items[0]["author_name"] == "Alice"

    # Outside bbox -> empty
    bob_out_bbox = await client.get(
        "/api/v1/live/reports",
        headers=bob["headers"],
        params={"min_lat": 48.8, "min_lng": 2.2, "max_lat": 48.9, "max_lng": 2.4},
    )
    assert bob_out_bbox.status_code == 200, bob_out_bbox.text
    assert bob_out_bbox.json()["data"] == []

    # Offline slowdown report already expired (> 30 min old) -> 422
    expired_ts = to_utc_iso(utc_now() - timedelta(minutes=45))
    expired_resp = await client.post(
        "/api/v1/live/reports",
        headers=alice["headers"],
        json={
            "category": "slowdown",
            "latitude": 45.777,
            "longitude": 3.087,
            "client_created_at": expired_ts,
        },
    )
    assert expired_resp.status_code == 422, expired_resp.text

    # Bob cannot delete Alice's report -> 403
    del_bob = await client.delete(f"/api/v1/live/reports/{created['id']}", headers=bob["headers"])
    assert del_bob.status_code == 403, del_bob.text

    # Alice deletes her own report -> 204
    del_alice = await client.delete(f"/api/v1/live/reports/{created['id']}", headers=alice["headers"])
    assert del_alice.status_code == 204, del_alice.text

    # Now empty
    after_del = await client.get("/api/v1/live/reports", headers=bob["headers"])
    assert after_del.status_code == 200, after_del.text
    assert after_del.json()["data"] == []


@pytest.mark.asyncio
async def test_live_radar_report_permanent_no_note_and_manual_delete(test_env):
    client = test_env["client"]
    outbox = test_env["outbox"]
    alice = await register_verify_login(client, outbox, "Alice", "alice.radar@example.com")
    bob = await register_verify_login(client, outbox, "Bob", "bob.radar@example.com")

    # Radar ignores note and has no expiration
    create_resp = await client.post(
        "/api/v1/live/reports",
        headers=alice["headers"],
        json={
            "category": "radar",
            "latitude": 45.777,
            "longitude": 3.087,
            "note": "ignored",
        },
    )
    assert create_resp.status_code == 201, create_resp.text
    radar = create_resp.json()["data"]
    assert radar["category"] == "radar"
    assert radar["expires_at"] is None
    assert radar["note"] is None
    assert radar["is_mine"] is True

    # Visible to another user inside bbox
    bob_list = await client.get(
        "/api/v1/live/reports",
        headers=bob["headers"],
        params={"min_lat": 45.7, "min_lng": 3.0, "max_lat": 45.8, "max_lng": 3.2},
    )
    assert bob_list.status_code == 200, bob_list.text
    items = bob_list.json()["data"]
    assert len(items) == 1
    assert items[0]["id"] == radar["id"]
    assert items[0]["category"] == "radar"
    assert items[0]["expires_at"] is None
    assert items[0]["note"] is None
    assert items[0]["is_mine"] is False

    # Offline radar created 48h ago must NOT expire
    old_ts = to_utc_iso(utc_now() - timedelta(hours=48))
    old_radar_resp = await client.post(
        "/api/v1/live/reports",
        headers=alice["headers"],
        json={
            "category": "radar",
            "latitude": 45.780,
            "longitude": 3.090,
            "client_created_at": old_ts,
        },
    )
    assert old_radar_resp.status_code == 201, old_radar_resp.text
    old_radar = old_radar_resp.json()["data"]
    assert old_radar["expires_at"] is None

    # Remains visible until manually removed
    still_there = await client.get("/api/v1/live/reports", headers=bob["headers"])
    assert still_there.status_code == 200, still_there.text
    assert {r["id"] for r in still_there.json()["data"]} == {radar["id"], old_radar["id"]}

    # Manual delete by creator removes it
    del_resp = await client.delete(f"/api/v1/live/reports/{radar['id']}", headers=alice["headers"])
    assert del_resp.status_code == 204, del_resp.text

    after_del = await client.get("/api/v1/live/reports", headers=bob["headers"])
    assert after_del.status_code == 200, after_del.text
    assert [r["id"] for r in after_del.json()["data"]] == [old_radar["id"]]
