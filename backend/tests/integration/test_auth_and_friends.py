from __future__ import annotations

from tests.integration.conftest import extract_latest_verification_token, register_verify_login


async def test_health(test_env):
    resp = await test_env["client"].get("/api/v1/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


async def test_auth_full_flow(test_env):
    client = test_env["client"]
    outbox = test_env["outbox"]

    # Register
    r = await client.post(
        "/api/v1/auth/register",
        json={
            "name": "Alice",
            "email": "alice@example.com",
            "password": "Password123!",
            "default_car_capacity": 4,
        },
    )
    assert r.status_code == 201
    assert r.json()["user"]["email_verified"] is False

    # Duplicate register -> 409
    r_dup = await client.post(
        "/api/v1/auth/register",
        json={
            "name": "Alice2",
            "email": "alice@example.com",
            "password": "Password123!",
        },
    )
    assert r_dup.status_code == 409

    # Login allowed while unverified
    r_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "alice@example.com", "password": "Password123!", "device_name": "Web"},
    )
    assert r_login.status_code == 200
    token = r_login.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert r_login.json()["user"]["email_verified"] is False

    # /auth/me works for unverified
    r_me = await client.get("/api/v1/auth/me", headers=headers)
    assert r_me.status_code == 200
    assert r_me.json()["email_verified"] is False
    assert r_me.json()["default_car_capacity"] == 4

    # Protected route rejects unverified with 403
    r_trips = await client.get("/api/v1/trips", headers=headers)
    assert r_trips.status_code == 403

    # Verify via token from outbox
    verif_token = extract_latest_verification_token(outbox, "alice@example.com")
    r_verif = await client.post("/api/v1/auth/verify-email", json={"token": verif_token})
    assert r_verif.status_code == 200

    # Re-using token -> 400
    r_verif2 = await client.post("/api/v1/auth/verify-email", json={"token": verif_token})
    assert r_verif2.status_code == 400

    # Now /trips and PATCH /auth/me work
    assert (await client.get("/api/v1/trips", headers=headers)).status_code == 200
    r_patch = await client.patch(
        "/api/v1/auth/me",
        headers=headers,
        json={"name": "Alice Martin", "default_car_capacity": 6},
    )
    assert r_patch.status_code == 200
    assert r_patch.json()["name"] == "Alice Martin"
    assert r_patch.json()["default_car_capacity"] == 6

    # Auth config & google disabled -> 503
    r_cfg = await client.get("/api/v1/auth/config")
    assert r_cfg.status_code == 200
    assert r_cfg.json()["google_enabled"] is False
    r_g = await client.post("/api/v1/auth/google", json={"id_token": "fake"})
    assert r_g.status_code == 503

    # Logout revokes token
    r_out = await client.post("/api/v1/auth/logout", headers=headers)
    assert r_out.status_code == 204
    assert (await client.get("/api/v1/auth/me", headers=headers)).status_code == 401


async def test_friends_requests_and_reverse_auto_accept(test_env):
    client = test_env["client"]
    outbox = test_env["outbox"]

    alice = await register_verify_login(client, outbox, "Alice", "alice@ex.com")
    bob = await register_verify_login(client, outbox, "Bob", "bob@ex.com")
    carol = await register_verify_login(client, outbox, "Carol", "carol@ex.com")

    # Self request -> 422
    r_self = await client.post(
        "/api/v1/friends/requests",
        headers=alice["headers"],
        json={"email": "alice@ex.com"},
    )
    assert r_self.status_code == 422

    # Alice -> Bob
    r1 = await client.post(
        "/api/v1/friends/requests",
        headers=alice["headers"],
        json={"email": "bob@ex.com"},
    )
    assert r1.status_code == 201
    assert r1.json()["status"] == "pending"

    # Duplicate -> 409
    r_dup = await client.post(
        "/api/v1/friends/requests",
        headers=alice["headers"],
        json={"user_id": bob["user"]["id"]},
    )
    assert r_dup.status_code == 409

    # Reverse request Bob -> Alice auto-accepts
    r_rev = await client.post(
        "/api/v1/friends/requests",
        headers=bob["headers"],
        json={"email": "alice@ex.com"},
    )
    assert r_rev.status_code == 201
    assert r_rev.json()["status"] == "accepted"

    # Verify both see each other as friends
    fa = (await client.get("/api/v1/friends", headers=alice["headers"])).json()["data"]
    assert len(fa["friends"]) == 1
    assert fa["friends"][0]["email"] == "bob@ex.com"

    # Delete friendship
    rd = await client.delete(f"/api/v1/friends/{bob['user']['id']}", headers=alice["headers"])
    assert rd.status_code == 204
    fa2 = (await client.get("/api/v1/friends", headers=alice["headers"])).json()["data"]
    assert fa2["friends"] == []

    # Decline + reopen flow with Carol
    rc = await client.post(
        "/api/v1/friends/requests",
        headers=alice["headers"],
        json={"email": "carol@ex.com"},
    )
    req_id = rc.json()["id"]
    r_dec = await client.post(f"/api/v1/friends/requests/{req_id}/decline", headers=carol["headers"])
    assert r_dec.status_code == 200
    assert r_dec.json()["status"] == "declined"

    # Re-request reopens as pending
    rc2 = await client.post(
        "/api/v1/friends/requests",
        headers=alice["headers"],
        json={"email": "carol@ex.com"},
    )
    assert rc2.status_code == 201
    assert rc2.json()["status"] == "pending"

    # Carol accepts
    r_acc = await client.post(f"/api/v1/friends/requests/{rc2.json()['id']}/accept", headers=carol["headers"])
    assert r_acc.status_code == 200
    assert r_acc.json()["status"] == "accepted"
