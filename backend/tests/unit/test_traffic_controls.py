from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from app.services.overpass_service import (
    filter_and_dedupe_traffic_controls,
    merge_traffic_controls,
)
from app.services.valhalla_service import enrich_valhalla_traffic_controls


def _encode_polyline6(coords: list[tuple[float, float]]) -> str:
    """Encode [(lng, lat), ...] into Valhalla polyline6."""
    out: list[str] = []
    prev_lat = 0
    prev_lng = 0

    def _enc(value: int) -> None:
        v = ~(value << 1) if value < 0 else (value << 1)
        while v >= 0x20:
            out.append(chr((0x20 | (v & 0x1F)) + 63))
            v >>= 5
        out.append(chr(v + 63))

    for lng, lat in coords:
        ilat = int(round(lat * 1e6))
        ilng = int(round(lng * 1e6))
        _enc(ilat - prev_lat)
        _enc(ilng - prev_lng)
        prev_lat = ilat
        prev_lng = ilng
    return "".join(out)


def test_filter_keeps_on_route_and_rejects_side_street_nodes():
    # Straight west-east leg along lat=49.29000 from lng=1.00000 to lng=1.00400
    leg_coords = [[1.00000, 49.29000], [1.00200, 49.29000], [1.00400, 49.29000]]
    elements = [
        # ~5m north of route -> kept
        {"type": "node", "id": 1, "lat": 49.290045, "lon": 1.00100, "tags": {"highway": "stop"}},
        # ~20m north of route (side street) -> rejected (> 14m)
        {"type": "node", "id": 2, "lat": 49.29018, "lon": 1.00150, "tags": {"highway": "stop"}},
        # ~3m south of route -> kept
        {"type": "node", "id": 3, "lat": 49.289973, "lon": 1.00300, "tags": {"highway": "traffic_signals"}},
        # Irrelevant tag -> rejected
        {"type": "node", "id": 4, "lat": 49.29000, "lon": 1.00200, "tags": {"highway": "crossing"}},
    ]

    result = filter_and_dedupe_traffic_controls(elements, leg_coords)
    assert len(result) == 2
    assert result[0]["k"] == "stop"
    assert result[0]["i"] == 0
    assert result[1]["k"] == "signal"
    assert result[1]["i"] == 1


def test_dedupe_merges_same_kind_only():
    leg_coords = [[1.00000, 49.29000], [1.00400, 49.29000]]
    elements = [
        # Two traffic lights ~12m apart -> merged into 1
        {"type": "node", "id": 1, "lat": 49.29000, "lon": 1.00100, "tags": {"highway": "traffic_signals"}},
        {"type": "node", "id": 2, "lat": 49.29000, "lon": 1.00116, "tags": {"highway": "traffic_signals"}},
        # A stop sign ~10m from the traffic light -> kept because different kind
        {"type": "node", "id": 3, "lat": 49.29000, "lon": 1.00112, "tags": {"highway": "stop"}},
        # Second stop sign ~10m from first stop -> merged
        {"type": "node", "id": 4, "lat": 49.29000, "lon": 1.00125, "tags": {"highway": "stop"}},
        # Third stop sign ~30m away -> kept
        {"type": "node", "id": 5, "lat": 49.29000, "lon": 1.00155, "tags": {"highway": "stop"}},
    ]

    result = filter_and_dedupe_traffic_controls(elements, leg_coords)
    kinds = [r["k"] for r in result]
    assert kinds.count("signal") == 1
    assert kinds.count("stop") == 2


def test_merge_traffic_controls_uses_fallback_when_far_from_overpass():
    primary = [{"k": "signal", "lat": 49.29000, "lng": 1.00100, "i": 1}]
    fallback = [
        # Close to existing signal (~10m) -> deduped
        {"k": "signal", "lat": 49.29000, "lng": 1.00112, "i": 1},
        # Far from existing signal (~80m) -> added
        {"k": "signal", "lat": 49.29000, "lng": 1.00210, "i": 5},
    ]

    merged = merge_traffic_controls(primary, fallback)
    assert len(merged) == 2
    assert merged[0]["i"] == 1
    assert merged[1]["i"] == 5


@pytest.mark.asyncio
async def test_enrich_valhalla_traffic_controls_populates_missing_legs_only():
    shape0 = _encode_polyline6([(1.0000, 49.2900), (1.0020, 49.2900)])
    shape1 = _encode_polyline6([(1.0020, 49.2900), (1.0040, 49.2900)])
    data = {
        "trip": {
            "legs": [
                {"shape": shape0, "tm_traffic_controls": [{"k": "stop", "lat": 49.29, "lng": 1.001, "i": 0}]},
                {"shape": shape1},
            ]
        }
    }

    mock_fetch = AsyncMock(
        return_value=[[{"k": "signal", "lat": 49.29, "lng": 1.003, "i": 0}]]
    )
    with patch("app.services.valhalla_service.fetch_traffic_controls_for_legs", new=mock_fetch):
        updated = await enrich_valhalla_traffic_controls(data, timeout=5.0)

    assert updated is True
    assert mock_fetch.await_count == 1
    # Only leg 1 was missing tm_traffic_controls
    assert len(mock_fetch.await_args.args[0]) == 1
    assert data["trip"]["legs"][0]["tm_traffic_controls"] == [
        {"k": "stop", "lat": 49.29, "lng": 1.001, "i": 0}
    ]
    assert data["trip"]["legs"][1]["tm_traffic_controls"] == [
        {"k": "signal", "lat": 49.29, "lng": 1.003, "i": 0}
    ]

    # Second call should be a no-op because both legs now have the key
    with patch("app.services.valhalla_service.fetch_traffic_controls_for_legs", new=mock_fetch):
        updated_again = await enrich_valhalla_traffic_controls(data, timeout=5.0)
    assert updated_again is False
