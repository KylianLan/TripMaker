from __future__ import annotations

import asyncio
from datetime import timedelta
from decimal import Decimal
from unittest.mock import AsyncMock, patch

from sqlalchemy import select

import app.core.database as db_module
from app.core.security import to_utc_iso, utc_now
from app.models.poi import POI
from app.models.trip import Trip
from app.services.valhalla_service import ValhallaError
from tests.integration.conftest import make_fake_route, register_verify_login


async def _seed_pois():
    async with db_module.SessionLocal() as db:
        pois = [
            POI(
                osm_type="node",
                osm_id=101,
                name="Puy de Dôme",
                category="viewpoint",
                latitude=Decimal("45.7720110"),
                longitude=Decimal("2.9642010"),
                osm_tags={"tourism": "viewpoint", "wikipedia": "fr:Puy_de_Dôme"},
                source="overpass",
            ),
            POI(
                osm_type="node",
                osm_id=102,
                name="Château de Murol",
                category="castle",
                latitude=Decimal("45.5786000"),
                longitude=Decimal("2.9447000"),
                osm_tags={"historic": "castle"},
                source="overpass",
            ),
            POI(
                osm_type="node",
                osm_id=103,
                name="Cascade de Queureuilh",
                category="waterfall",
                latitude=Decimal("45.5950000"),
                longitude=Decimal("2.8450000"),
                osm_tags={"waterway": "waterfall"},
                source="overpass",
            ),
            POI(
                osm_type="node",
                osm_id=104,
                name="Puy de Pariou",
                category="volcano",
                latitude=Decimal("45.7966000"),
                longitude=Decimal("2.9711000"),
                osm_tags={"natural": "volcano"},
                source="overpass",
            ),
            POI(
                osm_type="node",
                osm_id=105,
                name="Plateau de Gergovie",
                category="monument",
                latitude=Decimal("45.7211000"),
                longitude=Decimal("3.1260000"),
                osm_tags={"historic": "monument"},
                source="overpass",
            ),
        ]
        db.add_all(pois)
        await db.commit()


async def _make_accepted_friends(client, users: list[dict]):
    owner = users[0]
    for other in users[1:]:
        r = await client.post(
            "/api/v1/friends/requests",
            headers=owner["headers"],
            json={"user_id": other["user"]["id"]},
        )
        assert r.status_code == 201
        req_id = r.json()["id"]
        ra = await client.post(f"/api/v1/friends/requests/{req_id}/accept", headers=other["headers"])
        assert ra.status_code == 200


async def _generate_and_wait(client, headers, payload) -> dict:
    with (
        patch("app.services.overpass_service._query_overpass_mirrors", new=AsyncMock(return_value=[])),
        patch("app.services.wikipedia_service.enrich_pois_parallel", new=AsyncMock(side_effect=lambda p: p)),
        patch("app.services.ollama_service._call_ollama_chat", new=AsyncMock(side_effect=RuntimeError("offline"))),
        patch("app.services.trip_generator.compute_route", new=AsyncMock(side_effect=make_fake_route)),
    ):
        r = await client.post("/api/v1/trips/generate", headers=headers, json=payload)
        assert r.status_code == 202, r.text
        job_id = r.json()["job_id"]
        for _ in range(50):
            rs = await client.get(f"/api/v1/trips/generate/{job_id}", headers=headers)
            assert rs.status_code == 200
            status_data = rs.json()
            if status_data["status"] == "completed":
                return status_data
            if status_data["status"] == "failed":
                raise AssertionError(f"Job failed: {status_data}")
            await asyncio.sleep(0.05)
    raise AssertionError("Job timed out")


async def test_full_trip_lifecycle_social_stops_avoid_zones_and_sync(test_env):
    client = test_env["client"]
    outbox = test_env["outbox"]

    await _seed_pois()

    alice = await register_verify_login(client, outbox, "Alice", "alice@t.com", car_capacity=2)
    bob = await register_verify_login(client, outbox, "Bob", "bob@t.com")
    carol = await register_verify_login(client, outbox, "Carol", "carol@t.com")
    await _make_accepted_friends(client, [alice, bob, carol])

    # 1. Generate a CAR trip (capacity 2)
    gen_payload = {
        "transport_mode": "car",
        "car_capacity": 2,
        "start": {"label": "Clermont-Ferrand", "latitude": 45.777222, "longitude": 3.087025},
        "end": {"label": "Clermont-Ferrand", "latitude": 45.777222, "longitude": 3.087025},
        "max_distance_km": 120,
        "max_duration_minutes": 240,
        "themes": ["forest", "villages"],
    }
    job = await _generate_and_wait(client, alice["headers"], gen_payload)
    trip_id = job["trip_id"]
    assert trip_id is not None

    # 2. Detail & GPX & navigation bundle & reroute
    detail = (await client.get(f"/api/v1/trips/{trip_id}", headers=alice["headers"])).json()["data"]
    assert detail["transport_mode"] == "car"
    assert detail["themes"] == ["forest", "villages"]
    assert detail["max_passengers"] == 2
    assert len(detail["stops"]) >= 2
    assert detail["external_gps_links"]["gpx_download_url"] == f"/api/v1/trips/{trip_id}/export/gpx"
    assert detail["route_geojson"]["type"] == "LineString"
    assert detail["bbox"] is not None

    gpx_resp = await client.get(f"/api/v1/trips/{trip_id}/export/gpx", headers=alice["headers"])
    assert gpx_resp.status_code == 200
    assert "application/gpx+xml" in gpx_resp.headers["content-type"]
    assert "attachment;" in gpx_resp.headers["content-disposition"]

    bundle_resp = await client.get(f"/api/v1/trips/{trip_id}/navigation-bundle", headers=alice["headers"])
    assert bundle_resp.status_code == 200
    assert bundle_resp.json()["data"]["trip_id"] == trip_id

    with patch("app.api.v1.endpoints.trips.compute_route", new=AsyncMock(side_effect=make_fake_route)):
        reroute_resp = await client.post(
            f"/api/v1/trips/{trip_id}/reroute",
            headers=alice["headers"],
            json={"latitude": 45.76, "longitude": 3.05},
        )
    assert reroute_resp.status_code == 200
    assert reroute_resp.json()["data"]["total_distance_meters"] > 0

    # 3. Invite Bob (OK: 1 creator + 1 Bob = 2 == cap), then invite Carol (409 capacity!)
    ri1 = await client.post(
        f"/api/v1/trips/{trip_id}/invitations",
        headers=alice["headers"],
        json={"friend_user_id": bob["user"]["id"]},
    )
    assert ri1.status_code == 201
    assert ri1.json()["status"] == "pending"

    # Bob sees invitation in GET /invitations
    invs = (await client.get("/api/v1/invitations", headers=bob["headers"])).json()["data"]
    assert len(invs) == 1
    assert invs[0]["trip"]["id"] == trip_id

    # Capacity exceeded for Carol
    ri2 = await client.post(
        f"/api/v1/trips/{trip_id}/invitations",
        headers=alice["headers"],
        json={"friend_user_id": carol["user"]["id"]},
    )
    assert ri2.status_code == 409

    # Bob accepts
    ra = await client.post(f"/api/v1/trips/{trip_id}/invitations/accept", headers=bob["headers"])
    assert ra.status_code == 200
    assert ra.json()["status"] == "accepted"

    # 4. Share with Carol as viewer (does not consume traveler seat)
    rs = await client.post(
        f"/api/v1/trips/{trip_id}/share",
        headers=alice["headers"],
        json={"friend_user_id": carol["user"]["id"]},
    )
    assert rs.status_code == 201
    assert rs.json()["role"] == "viewer"
    assert (await client.get(f"/api/v1/trips/{trip_id}", headers=carol["headers"])).status_code == 200

    # 5. Avoid zones CRUD: allowed for accepted traveler (Bob), forbidden for viewer (Carol)
    zone_payload = {
        "label": "Travaux D941",
        "reason_category": "roadworks",
        "reason_details": "Route barrée",
        "polygon_geojson": {
            "type": "Polygon",
            "coordinates": [[[2.99, 45.76], [3.01, 45.76], [3.01, 45.78], [2.99, 45.78], [2.99, 45.76]]],
        },
    }
    r_z_forbid = await client.post(f"/api/v1/trips/{trip_id}/avoid-zones", headers=carol["headers"], json=zone_payload)
    assert r_z_forbid.status_code == 403

    with patch("app.services.trip_generator.compute_route", new=AsyncMock(side_effect=make_fake_route)):
        r_z_ok = await client.post(f"/api/v1/trips/{trip_id}/avoid-zones", headers=bob["headers"], json=zone_payload)
    assert r_z_ok.status_code == 201
    zone_id = r_z_ok.json()["avoid_zone"]["id"]
    assert r_z_ok.json()["avoid_zone"]["reason_category"] == "roadworks"

    # Valhalla polygon error rolls back and returns 422
    with patch(
        "app.services.trip_generator.compute_route",
        new=AsyncMock(side_effect=ValhallaError("exclude_polygons perimeter too large", status_code=422, is_exclude_polygon_error=True)),
    ):
        r_z_err = await client.post(f"/api/v1/trips/{trip_id}/avoid-zones", headers=alice["headers"], json=zone_payload)
    assert r_z_err.status_code == 422

    # Update & delete avoid zone
    r_z_upd = await client.patch(
        f"/api/v1/trips/{trip_id}/avoid-zones/{zone_id}",
        headers=alice["headers"],
        json={"reason_category": "weather", "label": "Verglas"},
    )
    assert r_z_upd.status_code == 200
    assert r_z_upd.json()["avoid_zone"]["reason_category"] == "weather"

    with patch("app.services.trip_generator.compute_route", new=AsyncMock(side_effect=make_fake_route)):
        r_z_del = await client.delete(f"/api/v1/trips/{trip_id}/avoid-zones/{zone_id}", headers=alice["headers"])
    assert r_z_del.status_code == 204

    # 6. Stops reorder, regenerate, delete
    stop_ids = [s["id"] for s in detail["stops"]]
    reversed_ids = list(reversed(stop_ids))
    with patch("app.services.trip_generator.compute_route", new=AsyncMock(side_effect=make_fake_route)):
        r_reord = await client.put(
            f"/api/v1/trips/{trip_id}/stops/reorder",
            headers=alice["headers"],
            json={"stop_ids": reversed_ids},
        )
    assert r_reord.status_code == 200
    assert [s["id"] for s in r_reord.json()["data"]["stops"]] == reversed_ids

    with (
        patch("app.services.overpass_service._query_overpass_mirrors", new=AsyncMock(return_value=[])),
        patch("app.services.wikipedia_service.enrich_pois_parallel", new=AsyncMock(side_effect=lambda p: p)),
        patch("app.services.ollama_service._call_ollama_chat", new=AsyncMock(side_effect=RuntimeError("offline"))),
        patch("app.services.trip_generator.compute_route", new=AsyncMock(side_effect=make_fake_route)),
    ):
        r_regen = await client.post(
            f"/api/v1/trips/{trip_id}/stops/{reversed_ids[0]}/regenerate",
            headers=alice["headers"],
        )
    assert r_regen.status_code == 200

    with patch("app.services.trip_generator.compute_route", new=AsyncMock(side_effect=make_fake_route)):
        r_sdel = await client.delete(
            f"/api/v1/trips/{trip_id}/stops/{reversed_ids[-1]}",
            headers=alice["headers"],
        )
    assert r_sdel.status_code == 200
    assert len(r_sdel.json()["data"]["stops"]) == len(stop_ids) - 1

    # 7. Switch transport_mode -> bike (unlimited) allows inviting Carol as traveler
    with patch("app.services.trip_generator.compute_route", new=AsyncMock(side_effect=make_fake_route)):
        r_bike = await client.patch(
            f"/api/v1/trips/{trip_id}",
            headers=alice["headers"],
            json={"transport_mode": "bike"},
        )
    assert r_bike.status_code == 200
    assert r_bike.json()["data"]["max_passengers"] is None

    ri_carol = await client.post(
        f"/api/v1/trips/{trip_id}/invitations",
        headers=alice["headers"],
        json={"friend_user_id": carol["user"]["id"]},
    )
    assert ri_carol.status_code == 201
    await client.post(f"/api/v1/trips/{trip_id}/invitations/accept", headers=carol["headers"])

    # Switching back to motorcycle (max=2) fails with 409 because 3 travelers (Alice + Bob + Carol)
    r_moto_fail = await client.patch(
        f"/api/v1/trips/{trip_id}",
        headers=alice["headers"],
        json={"transport_mode": "motorcycle"},
    )
    assert r_moto_fail.status_code == 409

    # 8. Member delete -> status='left' (trip still visible to Alice)
    sync_before = to_utc_iso(utc_now() - timedelta(seconds=5))
    r_bob_del = await client.delete(f"/api/v1/trips/{trip_id}", headers=bob["headers"])
    assert r_bob_del.status_code == 204
    bob_active = (await client.get("/api/v1/trips", headers=bob["headers"])).json()["data"]
    assert all(t["id"] != trip_id for t in bob_active)
    alice_active = (await client.get("/api/v1/trips", headers=alice["headers"])).json()["data"]
    assert any(t["id"] == trip_id for t in alice_active)

    # Differential sync returns trip with my_member_status='left'
    bob_sync = (await client.get(f"/api/v1/trips?updated_after={sync_before}", headers=bob["headers"])).json()["data"]
    assert any(t["id"] == trip_id and t["my_member_status"] == "left" for t in bob_sync)

    # 9. Complete -> hidden from active -> not yet in past-recap -> backdate -> appears in past-recap
    r_comp = await client.post(f"/api/v1/trips/{trip_id}/complete", headers=alice["headers"])
    assert r_comp.status_code == 200
    assert r_comp.json()["data"]["status"] == "completed"
    assert all(t["id"] != trip_id for t in (await client.get("/api/v1/trips", headers=alice["headers"])).json()["data"])
    assert (await client.get("/api/v1/trips/past-recap", headers=alice["headers"])).json()["data"] == []

    async with db_module.SessionLocal() as db:
        t = (await db.execute(select(Trip).where(Trip.id == trip_id))).scalar_one()
        t.completed_at = utc_now() - timedelta(days=40)
        await db.commit()

    recap = (await client.get("/api/v1/trips/past-recap", headers=alice["headers"])).json()
    assert recap["stats"]["trips_count"] == 1
    assert recap["data"][0]["id"] == trip_id

    # Owner delete -> soft delete, hidden from past-recap, returned in updated_after sync
    r_owner_del = await client.delete(f"/api/v1/trips/{trip_id}", headers=alice["headers"])
    assert r_owner_del.status_code == 204
    assert (await client.get("/api/v1/trips/past-recap", headers=alice["headers"])).json()["data"] == []
    alice_sync = (await client.get(f"/api/v1/trips?updated_after={sync_before}", headers=alice["headers"])).json()["data"]
    assert any(t["id"] == trip_id and t["deleted_at"] is not None for t in alice_sync)


async def test_generation_jobs_list_retry_and_delete(test_env):
    from app.models.generation_job import TripGenerationJob

    client = test_env["client"]
    outbox = test_env["outbox"]

    await _seed_pois()
    alice = await register_verify_login(client, outbox, "AliceJobs", "alice_jobs@t.com")

    payload = {
        "transport_mode": "car",
        "car_capacity": 4,
        "start": {"label": "Clermont-Ferrand", "latitude": 45.777222, "longitude": 3.087025},
        "end": {"label": "Clermont-Ferrand", "latitude": 45.777222, "longitude": 3.087025},
        "max_distance_km": 100,
        "max_duration_minutes": 180,
        "avoid_zones": [],
        "themes": ["sea"],
    }

    async with db_module.SessionLocal() as db:
        failed_job = TripGenerationJob(
            id="11111111-1111-4111-8111-111111111111",
            user_id=alice["user"]["id"],
            status="failed",
            request_payload=payload,
            error_message="Valhalla temporairement indisponible.",
            completed_at=utc_now(),
        )
        running_job = TripGenerationJob(
            id="22222222-2222-4222-8222-222222222222",
            user_id=alice["user"]["id"],
            status="llm_selecting",
            request_payload=payload,
        )
        db.add_all([failed_job, running_job])
        await db.commit()

    # 1. List returns both failed and in-progress jobs
    r_list = await client.get("/api/v1/trips/generation-jobs", headers=alice["headers"])
    assert r_list.status_code == 200
    jobs = r_list.json()["data"]
    assert {j["job_id"] for j in jobs} == {
        "11111111-1111-4111-8111-111111111111",
        "22222222-2222-4222-8222-222222222222",
    }
    failed_item = next(j for j in jobs if j["job_id"] == "11111111-1111-4111-8111-111111111111")
    assert failed_item["status"] == "failed"
    assert failed_item["error_message"] == "Valhalla temporairement indisponible."
    assert failed_item["start_label"] == "Clermont-Ferrand"
    assert failed_item["themes"] == ["sea"]

    # 2. Retry non-failed job -> 409
    r_retry_bad = await client.post(
        "/api/v1/trips/generation-jobs/22222222-2222-4222-8222-222222222222/retry",
        headers=alice["headers"],
    )
    assert r_retry_bad.status_code == 409

    # 3. Retry failed job -> 202, old failed job removed, new job succeeds
    with (
        patch("app.services.overpass_service._query_overpass_mirrors", new=AsyncMock(return_value=[])),
        patch("app.services.wikipedia_service.enrich_pois_parallel", new=AsyncMock(side_effect=lambda p: p)),
        patch("app.services.ollama_service._call_ollama_chat", new=AsyncMock(side_effect=RuntimeError("offline"))),
        patch("app.services.trip_generator.compute_route", new=AsyncMock(side_effect=make_fake_route)),
    ):
        r_retry = await client.post(
            "/api/v1/trips/generation-jobs/11111111-1111-4111-8111-111111111111/retry",
            headers=alice["headers"],
        )
        assert r_retry.status_code == 202
        new_job_id = r_retry.json()["job_id"]
        assert new_job_id != "11111111-1111-4111-8111-111111111111"
        for _ in range(50):
            rs = await client.get(f"/api/v1/trips/generate/{new_job_id}", headers=alice["headers"])
            if rs.json()["status"] == "completed":
                break
            await asyncio.sleep(0.05)

    # 4. Dismiss/delete running job -> 204 and disappears from list
    r_del = await client.delete(
        "/api/v1/trips/generation-jobs/22222222-2222-4222-8222-222222222222",
        headers=alice["headers"],
    )
    assert r_del.status_code == 204
    r_list_after = await client.get("/api/v1/trips/generation-jobs", headers=alice["headers"])
    assert r_list_after.status_code == 200
    assert r_list_after.json()["data"] == []


async def test_trip_rename_and_route_prefs_update(test_env):
    client = test_env["client"]
    outbox = test_env["outbox"]
    alice = await register_verify_login(client, outbox, "Alice", "alice-prefs@example.com")
    await _seed_pois()

    mock_route = AsyncMock(side_effect=make_fake_route)
    with (
        patch("app.services.overpass_service._query_overpass_mirrors", new=AsyncMock(return_value=[])),
        patch("app.services.wikipedia_service.enrich_pois_parallel", new=AsyncMock(side_effect=lambda p: p)),
        patch("app.services.ollama_service._call_ollama_chat", new=AsyncMock(side_effect=RuntimeError("offline"))),
        patch("app.services.trip_generator.compute_route", new=mock_route),
    ):
        r_gen = await client.post(
            "/api/v1/trips/generate",
            headers=alice["headers"],
            json={
                "transport_mode": "car",
                "start": {"label": "Clermont-Ferrand", "latitude": 45.777222, "longitude": 3.087025},
                "end": {"label": "Vichy", "latitude": 46.1278, "longitude": 3.4254},
                "max_distance_km": 120,
                "max_duration_minutes": 180,
                "avoid_highways": True,
                "avoid_tolls": True,
            },
        )
        assert r_gen.status_code == 202, r_gen.text
        job_id = r_gen.json()["job_id"]
        trip_id = None
        for _ in range(50):
            rs = await client.get(f"/api/v1/trips/generate/{job_id}", headers=alice["headers"])
            if rs.json()["status"] == "completed":
                trip_id = rs.json()["trip_id"]
                break
            await asyncio.sleep(0.05)
        assert trip_id is not None

    # Verify preferences persisted and passed to Valhalla
    assert any(
        call.kwargs.get("avoid_highways") is True and call.kwargs.get("avoid_tolls") is True
        for call in mock_route.call_args_list
    )
    r_detail = await client.get(f"/api/v1/trips/{trip_id}", headers=alice["headers"])
    assert r_detail.status_code == 200
    assert r_detail.json()["data"]["avoid_highways"] is True
    assert r_detail.json()["data"]["avoid_tolls"] is True

    # Whitespace-only title rejected with 422
    r_blank = await client.patch(
        f"/api/v1/trips/{trip_id}",
        headers=alice["headers"],
        json={"title": "   "},
    )
    assert r_blank.status_code == 422

    # Valid rename succeeds
    r_rename = await client.patch(
        f"/api/v1/trips/{trip_id}",
        headers=alice["headers"],
        json={"title": "Ma balade sans autoroute"},
    )
    assert r_rename.status_code == 200
    assert r_rename.json()["data"]["title"] == "Ma balade sans autoroute"

    # Toggle avoid_highways off -> triggers reroute with updated flags
    mock_reroute = AsyncMock(side_effect=make_fake_route)
    with patch("app.services.trip_generator.compute_route", new=mock_reroute):
        r_upd = await client.patch(
            f"/api/v1/trips/{trip_id}",
            headers=alice["headers"],
            json={"avoid_highways": False, "avoid_tolls": True},
        )
    assert r_upd.status_code == 200
    data = r_upd.json()["data"]
    assert data["avoid_highways"] is False
    assert data["avoid_tolls"] is True
    assert mock_reroute.called
    assert not mock_reroute.call_args.kwargs.get("avoid_highways", False)
    assert mock_reroute.call_args.kwargs.get("avoid_tolls") is True


async def test_user_llm_settings_and_custom_stops(test_env):
    client = test_env["client"]
    outbox = test_env["outbox"]
    alice = await register_verify_login(client, outbox, "Alice", "alice-llm@example.com")
    await _seed_pois()

    # 1. Configure external AI key via PATCH /auth/me (raw key must never be returned)
    raw_key = "AIzaSySecretKey1234567890"
    r_prof = await client.patch(
        "/api/v1/auth/me",
        headers=alice["headers"],
        json={"llm_provider": "gemini", "llm_model": "gemini-2.5-flash", "llm_api_key": raw_key},
    )
    assert r_prof.status_code == 200, r_prof.text
    prof = r_prof.json()
    assert prof["llm_provider"] == "gemini"
    assert prof["llm_model"] == "gemini-2.5-flash"
    assert prof["has_llm_api_key"] is True
    assert raw_key not in r_prof.text
    assert prof["llm_api_key_hint"] == "AIza••••7890"

    # 2. Invalid base URL -> 422
    r_bad_url = await client.patch(
        "/api/v1/auth/me",
        headers=alice["headers"],
        json={"llm_provider": "custom", "llm_base_url": "ftp://invalid"},
    )
    assert r_bad_url.status_code == 422

    # 3. Generate trip with a manual custom stop
    mock_route = AsyncMock(side_effect=make_fake_route)
    with (
        patch("app.services.overpass_service._query_overpass_mirrors", new=AsyncMock(return_value=[])),
        patch("app.services.wikipedia_service.enrich_pois_parallel", new=AsyncMock(side_effect=lambda p: p)),
        patch(
            "app.services.ollama_service._call_openai_compat_chat",
            new=AsyncMock(side_effect=RuntimeError("mock external offline")),
        ),
        patch("app.services.ollama_service._call_ollama_chat", new=AsyncMock(side_effect=RuntimeError("offline"))),
        patch("app.services.trip_generator.compute_route", new=mock_route),
    ):
        r_gen = await client.post(
            "/api/v1/trips/generate",
            headers=alice["headers"],
            json={
                "transport_mode": "car",
                "start": {"label": "Clermont-Ferrand", "latitude": 45.777222, "longitude": 3.087025},
                "end": {"label": "Clermont-Ferrand", "latitude": 45.777222, "longitude": 3.087025},
                "max_distance_km": 120,
                "max_duration_minutes": 240,
                "custom_stops": [
                    {"label": "Mon Point Perso", "latitude": 45.6500, "longitude": 3.2000}
                ],
            },
        )
        assert r_gen.status_code == 202, r_gen.text
        job_id = r_gen.json()["job_id"]
        trip_id = None
        for _ in range(50):
            rs = await client.get(f"/api/v1/trips/generate/{job_id}", headers=alice["headers"])
            if rs.json()["status"] == "completed":
                trip_id = rs.json()["trip_id"]
                break
            await asyncio.sleep(0.05)
        assert trip_id is not None

    r_detail = await client.get(f"/api/v1/trips/{trip_id}", headers=alice["headers"])
    assert r_detail.status_code == 200
    stops = r_detail.json()["data"]["stops"]
    custom = [s for s in stops if s["name"] == "Mon Point Perso"]
    assert len(custom) == 1
    assert custom[0]["category"] == "custom"
    assert custom[0]["poi_id"] is None

    # 4. Clear API key via empty string
    r_clear = await client.patch(
        "/api/v1/auth/me",
        headers=alice["headers"],
        json={"llm_api_key": "", "llm_provider": "ollama"},
    )
    assert r_clear.status_code == 200
    assert r_clear.json()["has_llm_api_key"] is False
    assert r_clear.json()["llm_api_key_hint"] is None


async def test_trip_without_max_duration(test_env):
    client = test_env["client"]
    outbox = test_env["outbox"]
    alice = await register_verify_login(client, outbox, "Alice", "alice-nodur@example.com")
    await _seed_pois()

    with (
        patch("app.services.overpass_service._query_overpass_mirrors", new=AsyncMock(return_value=[])),
        patch("app.services.wikipedia_service.enrich_pois_parallel", new=AsyncMock(side_effect=lambda p: p)),
        patch("app.services.ollama_service._call_ollama_chat", new=AsyncMock(side_effect=RuntimeError("offline"))),
        patch("app.services.trip_generator.compute_route", new=AsyncMock(side_effect=make_fake_route)),
    ):
        r_gen = await client.post(
            "/api/v1/trips/generate",
            headers=alice["headers"],
            json={
                "transport_mode": "car",
                "start": {"label": "Clermont-Ferrand", "latitude": 45.777222, "longitude": 3.087025},
                "end": {"label": "Clermont-Ferrand", "latitude": 45.777222, "longitude": 3.087025},
                "max_distance_km": 120,
                "max_duration_minutes": None,
            },
        )
        assert r_gen.status_code == 202, r_gen.text
        job_id = r_gen.json()["job_id"]
        trip_id = None
        for _ in range(50):
            rs = await client.get(f"/api/v1/trips/generate/{job_id}", headers=alice["headers"])
            if rs.json()["status"] == "completed":
                trip_id = rs.json()["trip_id"]
                break
            await asyncio.sleep(0.05)
        assert trip_id is not None

    r_detail = await client.get(f"/api/v1/trips/{trip_id}", headers=alice["headers"])
    assert r_detail.status_code == 200
    assert r_detail.json()["data"]["max_duration_seconds"] is None

