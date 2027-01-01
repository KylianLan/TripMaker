from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from app.services.geo_utils import decode_polyline6, encode_polyline6
from app.services.valhalla_service import compute_route


def test_encode_decode_polyline6_roundtrip():
    coords = [
        [3.087077, 45.777019],
        [3.089527, 45.777342],
        [3.120022, 45.790235],
    ]
    encoded = encode_polyline6(coords)
    assert isinstance(encoded, str) and len(encoded) > 0
    decoded = decode_polyline6(encoded)
    assert len(decoded) == len(coords)
    for (lng1, lat1), (lng2, lat2) in zip(coords, decoded):
        assert abs(lng1 - lng2) < 1e-5
        assert abs(lat1 - lat2) < 1e-5


@pytest.mark.asyncio
async def test_compute_route_falls_back_to_osrm_when_valhalla_fails():
    step1_geom = encode_polyline6([[3.087, 45.777], [3.088, 45.778]])
    step2_geom = encode_polyline6([[3.088, 45.778], [3.095, 45.782]])
    step3_geom = encode_polyline6([[3.095, 45.782], [3.120, 45.790]])
    step4_geom = encode_polyline6([[3.120, 45.790]])

    osrm_payload = {
        "code": "Ok",
        "routes": [
            {
                "distance": 3740.4,
                "duration": 570.0,
                "legs": [
                    {
                        "distance": 3740.4,
                        "duration": 570.0,
                        "steps": [
                            {
                                "name": "Rue Abbé Girard",
                                "distance": 120.0,
                                "duration": 20.0,
                                "geometry": step1_geom,
                                "maneuver": {"type": "depart", "modifier": "straight"},
                                "intersections": [],
                            },
                            {
                                "name": "Avenue Édouard Michelin",
                                "distance": 800.0,
                                "duration": 60.0,
                                "geometry": step2_geom,
                                "maneuver": {"type": "roundabout", "modifier": "right", "exit": 2},
                                "intersections": [
                                    {
                                        "lanes": [
                                            {"indications": ["left"], "valid": False},
                                            {"indications": ["straight"], "valid": True},
                                        ]
                                    }
                                ],
                            },
                            {
                                "name": "Rue des Gravanches",
                                "distance": 2820.4,
                                "duration": 490.0,
                                "geometry": step3_geom,
                                "maneuver": {"type": "turn", "modifier": "right"},
                                "intersections": [],
                            },
                            {
                                "name": "Rue des Gravanches",
                                "distance": 0.0,
                                "duration": 0.0,
                                "geometry": step4_geom,
                                "maneuver": {"type": "arrive", "modifier": "right"},
                                "intersections": [],
                            },
                        ],
                    }
                ],
            }
        ],
    }

    mock_osrm_resp = MagicMock()
    mock_osrm_resp.status_code = 200
    mock_osrm_resp.json.return_value = osrm_payload

    captured_get: dict = {}

    async def fake_post(url, json=None):
        raise httpx.ConnectError("All connection attempts failed")

    async def fake_get(url, params=None):
        captured_get["url"] = url
        captured_get["params"] = params
        return mock_osrm_resp

    mock_client = AsyncMock()
    mock_client.post.side_effect = fake_post
    mock_client.get.side_effect = fake_get
    mock_cm = AsyncMock()
    mock_cm.__aenter__.return_value = mock_client
    mock_cm.__aexit__.return_value = False

    with (
        patch("app.services.valhalla_service.httpx.AsyncClient", return_value=mock_cm),
        patch(
            "app.services.valhalla_service.fetch_traffic_controls_for_legs",
            new=AsyncMock(return_value=[[]]),
        ),
    ):
        result = await compute_route(
            [(45.777, 3.087), (45.790, 3.120)],
            "car",
            avoid_highways=True,
        )

    assert "routing.openstreetmap.de/routed-car" in captured_get["url"]
    assert "exclude" not in captured_get["params"]
    assert captured_get["params"]["geometries"] == "polyline6"
    assert result.total_distance_meters == 3740
    assert result.total_duration_seconds == 570
    assert result.route_geojson["type"] == "LineString"
    assert len(result.route_geojson["coordinates"]) == 4

    maneuvers = result.raw_response["trip"]["legs"][0]["maneuvers"]
    assert [m["type"] for m in maneuvers] == [1, 26, 10, 4]
    assert maneuvers[1]["roundabout_exit_count"] == 2
    assert "rond-point" in maneuvers[1]["instruction"].lower()
    assert "à droite" in maneuvers[2]["instruction"].lower()

    edge_attrs = result.raw_response["trip"]["legs"][0]["tm_edge_attrs"]
    assert any(a.get("tl") and len(a["tl"]) == 2 for a in edge_attrs)


@pytest.mark.asyncio
@pytest.mark.parametrize("status_code", [403, 404, 408, 429, 502])
async def test_compute_route_falls_back_to_osrm_on_http_status(status_code: int):
    step1_geom = encode_polyline6([[3.087, 45.777], [3.120, 45.790]])
    osrm_payload = {
        "code": "Ok",
        "routes": [
            {
                "distance": 1500.0,
                "duration": 180.0,
                "legs": [
                    {
                        "distance": 1500.0,
                        "duration": 180.0,
                        "steps": [
                            {
                                "name": "Avenue Centrale",
                                "distance": 1500.0,
                                "duration": 180.0,
                                "geometry": step1_geom,
                                "maneuver": {"type": "depart", "modifier": "straight"},
                                "intersections": [],
                            }
                        ],
                    }
                ],
            }
        ],
    }

    mock_valhalla_resp = MagicMock()
    mock_valhalla_resp.status_code = status_code
    mock_valhalla_resp.text = f"HTTP {status_code}"

    mock_osrm_resp = MagicMock()
    mock_osrm_resp.status_code = 200
    mock_osrm_resp.json.return_value = osrm_payload

    mock_client = AsyncMock()
    mock_client.post.return_value = mock_valhalla_resp
    mock_client.get.return_value = mock_osrm_resp
    mock_cm = AsyncMock()
    mock_cm.__aenter__.return_value = mock_client
    mock_cm.__aexit__.return_value = False

    with (
        patch("app.services.valhalla_service.httpx.AsyncClient", return_value=mock_cm),
        patch(
            "app.services.valhalla_service.fetch_traffic_controls_for_legs",
            new=AsyncMock(return_value=[[]]),
        ),
    ):
        result = await compute_route([(45.777, 3.087), (45.790, 3.120)], "car")

    mock_client.get.assert_awaited_once()
    assert result.total_distance_meters == 1500
    assert result.total_duration_seconds == 180
