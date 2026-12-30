from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.valhalla_service import compute_route


def _make_mock_client(captured: dict):
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "trip": {
            "legs": [{"summary": {"length": 12.0, "time": 900}, "shape": ""}],
            "summary": {"length": 12.0, "time": 900},
        }
    }

    async def fake_post(url, json=None):
        captured["url"] = url
        captured["body"] = json
        return mock_resp

    mock_client = AsyncMock()
    mock_client.post.side_effect = fake_post
    mock_cm = AsyncMock()
    mock_cm.__aenter__.return_value = mock_client
    mock_cm.__aexit__.return_value = False
    return mock_cm


@pytest.mark.asyncio
async def test_compute_route_avoid_highways_and_tolls_car():
    captured: dict = {}
    with patch("app.services.valhalla_service.httpx.AsyncClient", return_value=_make_mock_client(captured)):
        await compute_route(
            [(45.77, 3.08), (45.80, 3.15)],
            "car",
            avoid_highways=True,
            avoid_tolls=True,
        )
    assert captured["body"]["costing"] == "auto"
    assert captured["body"]["costing_options"] == {"auto": {"use_highways": 0.0, "use_tolls": 0.0}}


@pytest.mark.asyncio
async def test_compute_route_avoid_prefs_override_theme_highway_hint():
    captured: dict = {}
    with patch("app.services.valhalla_service.httpx.AsyncClient", return_value=_make_mock_client(captured)):
        await compute_route(
            [(45.77, 3.08), (45.80, 3.15)],
            "motorcycle",
            themes=["forest"],
            avoid_highways=True,
            avoid_tolls=False,
        )
    assert captured["body"]["costing"] == "motorcycle"
    assert captured["body"]["costing_options"] == {
        "motorcycle": {"use_highways": 0.0, "use_trails": 0.1}
    }


@pytest.mark.asyncio
async def test_compute_route_bike_ignores_highway_and_toll_flags():
    captured: dict = {}
    with patch("app.services.valhalla_service.httpx.AsyncClient", return_value=_make_mock_client(captured)):
        await compute_route(
            [(45.77, 3.08), (45.80, 3.15)],
            "bike",
            avoid_highways=True,
            avoid_tolls=True,
        )
    assert captured["body"]["costing"] == "bicycle"
    assert "costing_options" not in captured["body"]
