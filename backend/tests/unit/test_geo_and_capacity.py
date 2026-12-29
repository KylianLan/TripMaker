from __future__ import annotations

import pytest

from app.services.geo_utils import (
    compute_bbox,
    decode_polyline6,
    haversine_meters,
    normalize_and_validate_polygon,
    optimize_stop_order,
    point_in_any_polygon,
    resolve_max_passengers,
    slugify,
    tour_length_meters,
)


def _encode_polyline6(coords_lat_lng: list[tuple[float, float]]) -> str:
    def _enc(val: int) -> str:
        val = ~(val << 1) if val < 0 else (val << 1)
        out = []
        while val >= 0x20:
            out.append(chr((0x20 | (val & 0x1F)) + 63))
            val >>= 5
        out.append(chr(val + 63))
        return "".join(out)

    prev_lat = 0
    prev_lng = 0
    parts = []
    for lat, lng in coords_lat_lng:
        ilat = round(lat * 1e6)
        ilng = round(lng * 1e6)
        parts.append(_enc(ilat - prev_lat))
        parts.append(_enc(ilng - prev_lng))
        prev_lat = ilat
        prev_lng = ilng
    return "".join(parts)


def test_resolve_max_passengers():
    assert resolve_max_passengers("car", 5) == 5
    assert resolve_max_passengers("car", 0) == 1
    assert resolve_max_passengers("car", 15) == 9
    assert resolve_max_passengers("motorcycle", 7) == 2
    assert resolve_max_passengers("bike", 5) is None
    with pytest.raises(ValueError):
        resolve_max_passengers("plane", 5)


def test_decode_polyline6_and_bbox():
    raw = [(45.777222, 3.087025), (45.772011, 2.964201), (45.750000, 3.050000)]
    encoded = _encode_polyline6(raw)
    decoded = decode_polyline6(encoded)
    assert len(decoded) == 3
    # GeoJSON [lng, lat] order
    assert decoded[0] == pytest.approx([3.087025, 45.777222], abs=1e-5)
    assert decoded[1] == pytest.approx([2.964201, 45.772011], abs=1e-5)
    bbox = compute_bbox(decoded)
    assert bbox == [2.964201, 45.75, 3.087025, 45.777222]

    with pytest.raises(ValueError):
        decode_polyline6("abc")


def test_polygon_validation_and_point_filter():
    # Auto-close ring with 3+ points
    poly = {
        "type": "Polygon",
        "coordinates": [[[2.99, 45.76], [3.01, 45.76], [3.01, 45.78], [2.99, 45.78]]],
    }
    normalized = normalize_and_validate_polygon(poly)
    assert normalized["coordinates"][0][0] == normalized["coordinates"][0][-1]
    assert len(normalized["coordinates"][0]) == 5

    # Inside / outside check
    assert point_in_any_polygon(45.77, 3.00, [normalized]) is True
    assert point_in_any_polygon(45.80, 3.00, [normalized]) is False

    # Invalid type
    with pytest.raises(ValueError):
        normalize_and_validate_polygon({"type": "Point", "coordinates": [3.0, 45.7]})

    # Self-intersecting bowtie polygon
    with pytest.raises(ValueError):
        normalize_and_validate_polygon(
            {
                "type": "Polygon",
                "coordinates": [[[0, 0], [2, 2], [2, 0], [0, 2], [0, 0]]],
            }
        )


def test_optimize_stop_order_improves_detour():
    start = (45.77, 3.00)
    end = (45.77, 3.00)
    # Deliberately crossed points along a line east/west
    pts = [
        (45.77, 3.30),  # far east
        (45.77, 3.05),  # near east
        (45.77, 3.20),  # mid east
        (45.77, 3.12),  # near-mid east
    ]
    raw_len = tour_length_meters(start, pts, end)
    order = optimize_stop_order(start, pts, end)
    opt_len = tour_length_meters(start, [pts[i] for i in order], end)
    assert sorted(order) == [0, 1, 2, 3]
    assert opt_len <= raw_len
    assert haversine_meters(45.77, 3.00, 45.77, 3.00) == 0.0


def test_slugify():
    assert slugify("Boucle des Volcans d'Auvergne !") == "boucle-des-volcans-d-auvergne"
