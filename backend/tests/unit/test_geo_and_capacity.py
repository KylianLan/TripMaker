from __future__ import annotations

import pytest

from app.services.geo_utils import (
    analyze_non_expressway_overlap,
    compute_bbox,
    compute_search_area,
    decode_polyline6,
    haversine_meters,
    is_expressway_maneuver,
    normalize_and_validate_polygon,
    optimize_stop_order,
    order_loop_stops,
    point_in_any_polygon,
    resolve_max_passengers,
    select_loop_spread_candidates,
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


def test_compute_search_area_loop_radius():
    area = compute_search_area(49.29, 0.98, 49.29, 0.98, max_distance_km=80, max_duration_minutes=240, transport_mode="car")
    assert area.is_loop is True
    # d_eff = min(80, 60 * (195/60)) = 80 -> radius = 80 / 3.2 = 25 km
    assert area.radius_m == pytest.approx(25000.0, abs=10.0)

    big_area = compute_search_area(
        49.287, 1.011, 49.287, 1.011, max_distance_km=350, max_duration_minutes=600, transport_mode="car"
    )
    assert big_area.is_loop is True
    # d_eff = min(350, 60 * (555/60)) = 350 -> radius = 350 / 3.2 = 109.375 km (<= 120 km cap)
    assert big_area.radius_m == pytest.approx(109375.0, abs=10.0)

    no_dur_area = compute_search_area(
        49.287, 1.011, 49.287, 1.011, max_distance_km=160, max_duration_minutes=None, transport_mode="car"
    )
    assert no_dur_area.is_loop is True
    assert no_dur_area.radius_m == pytest.approx(50000.0, abs=10.0)

    no_dist_area = compute_search_area(
        49.287, 1.011, 49.287, 1.011, max_distance_km=None, max_duration_minutes=180, transport_mode="car"
    )
    assert no_dist_area.is_loop is True
    # d_eff = 60 * ((180 - 45) / 60) = 135 -> radius = 135 / 3.2 = 42.1875 km
    assert no_dist_area.radius_m == pytest.approx(42187.5, abs=10.0)


def test_select_loop_spread_candidates_distinct_bearings():
    start = (49.29, 0.98)
    cands = [
        {"id": 1, "name": "N1", "latitude": 49.40, "longitude": 0.98},
        {"id": 2, "name": "N2", "latitude": 49.41, "longitude": 0.99},
        {"id": 3, "name": "N3", "latitude": 49.42, "longitude": 0.97},
        {"id": 4, "name": "E1", "latitude": 49.29, "longitude": 1.15},
        {"id": 5, "name": "S1", "latitude": 49.18, "longitude": 0.98},
        {"id": 6, "name": "W1", "latitude": 49.29, "longitude": 0.80},
    ]
    chosen = select_loop_spread_candidates(cands, start, 4)
    ids = {c["id"] for c in chosen}
    assert 1 in ids
    assert {4, 5, 6}.issubset(ids)


def test_order_loop_stops_cyclic():
    start = (49.29, 0.98)
    # 4 compass points given in crossing order (N, S, E, W)
    pts = [
        (49.39, 0.98),  # N (0)
        (49.19, 0.98),  # S (1)
        (49.29, 1.12),  # E (2)
        (49.29, 0.84),  # W (3)
    ]
    order = order_loop_stops(start, pts)
    assert sorted(order) == [0, 1, 2, 3]
    # Opposite pairs (N=0, S=1) and (E=2, W=3) must not be adjacent in a non-crossing loop
    for i in range(3):
        pair = {order[i], order[i + 1]}
        assert pair not in ({0, 1}, {2, 3})


def test_is_expressway_maneuver():
    assert is_expressway_maneuver({"highway": True, "street_names": ["D 913"]}) is True
    assert is_expressway_maneuver({"type": 20, "street_names": ["Bretelle"]}) is True
    assert is_expressway_maneuver({"street_names": ["A 13"]}) is True
    assert is_expressway_maneuver({"street_names": ["N 138"]}) is True
    assert is_expressway_maneuver({"street_names": ["Rocade Sud"]}) is True
    assert is_expressway_maneuver({"street_names": ["D 913"]}) is False
    assert is_expressway_maneuver({"street_names": ["Rue de la Paix"]}) is False


def test_analyze_non_expressway_overlap():
    start = (49.290, 0.980)
    # Outbound leg goes north along 0.980 from 49.290 to 49.340 (~5.5 km)
    outbound = [(49.290 + i * 0.005, 0.980) for i in range(11)]
    # Return leg retraces exact same coordinates backwards
    inbound = list(reversed(outbound))
    anchors = [start, (49.340, 0.980)]

    # 1. On a regular road (D 913), significant overlap is detected (excluding 500m around anchors)
    valhalla_regular = {
        "trip": {
            "legs": [
                {
                    "shape": _encode_polyline6(outbound),
                    "maneuvers": [{"begin_shape_index": 0, "end_shape_index": 10, "street_names": ["D 913"]}],
                },
                {
                    "shape": _encode_polyline6(inbound),
                    "maneuvers": [{"begin_shape_index": 0, "end_shape_index": 10, "street_names": ["D 913"]}],
                },
            ]
        }
    }
    res_reg = analyze_non_expressway_overlap(valhalla_regular, anchors, exclusion_radius_m=500.0)
    assert res_reg.overlap_meters > 3000.0
    assert res_reg.worst_leg_index == 1
    assert res_reg.other_leg_index == 0
    assert res_reg.overlap_midpoint is not None

    # 2. On a motorway (A 13 / highway=True), overlap is ignored
    valhalla_highway = {
        "trip": {
            "legs": [
                {
                    "shape": _encode_polyline6(outbound),
                    "maneuvers": [{"begin_shape_index": 0, "end_shape_index": 10, "highway": True, "street_names": ["A 13"]}],
                },
                {
                    "shape": _encode_polyline6(inbound),
                    "maneuvers": [{"begin_shape_index": 0, "end_shape_index": 10, "highway": True, "street_names": ["A 13"]}],
                },
            ]
        }
    }
    res_hw = analyze_non_expressway_overlap(valhalla_highway, anchors, exclusion_radius_m=500.0)
    assert res_hw.overlap_meters == 0.0

    # 3. Short route entirely within 500m of anchor is ignored
    short_out = [(49.290, 0.980), (49.292, 0.980), (49.294, 0.980)]
    short_in = list(reversed(short_out))
    valhalla_short = {
        "trip": {
            "legs": [
                {"shape": _encode_polyline6(short_out), "maneuvers": [{"begin_shape_index": 0, "end_shape_index": 2, "street_names": ["Rue X"]}]},
                {"shape": _encode_polyline6(short_in), "maneuvers": [{"begin_shape_index": 0, "end_shape_index": 2, "street_names": ["Rue X"]}]},
            ]
        }
    }
    res_short = analyze_non_expressway_overlap(valhalla_short, [start], exclusion_radius_m=500.0)
    assert res_short.overlap_meters == 0.0
