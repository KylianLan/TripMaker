from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass
from typing import Any

from shapely.geometry import Point, Polygon, shape

EARTH_RADIUS_M = 6371000.0
LOOP_THRESHOLD_M = 200.0
MAX_SEARCH_RADIUS_KM = 120.0

TRANSPORT_AVG_SPEED_KMH: dict[str, float] = {
    "car": 60.0,
    "motorcycle": 60.0,
    "bike": 15.0,
}


def resolve_max_passengers(transport_mode: str, car_capacity: int) -> int | None:
    if transport_mode == "car":
        return max(1, min(9, int(car_capacity)))
    if transport_mode == "motorcycle":
        return 2
    if transport_mode == "bike":
        return None
    raise ValueError(f"Mode de transport inconnu : {transport_mode}")


def haversine_meters(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)
    a = (
        math.sin(dphi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return EARTH_RADIUS_M * c


def decode_polyline6(encoded: str) -> list[list[float]]:
    """Decode a Valhalla polyline6 string into GeoJSON [lng, lat] coordinates."""
    coords: list[list[float]] = []
    index = 0
    lat = 0
    lng = 0
    length = len(encoded)
    while index < length:
        for is_lng in (False, True):
            shift = 0
            result = 0
            while True:
                if index >= length:
                    raise ValueError("Polyline6 invalide : chaîne tronquée.")
                b = ord(encoded[index]) - 63
                index += 1
                result |= (b & 0x1F) << shift
                shift += 5
                if b < 0x20:
                    break
            delta = ~(result >> 1) if (result & 1) else (result >> 1)
            if is_lng:
                lng += delta
            else:
                lat += delta
        coords.append([round(lng / 1e6, 6), round(lat / 1e6, 6)])
    return coords


def encode_polyline6(coords: list[list[float]]) -> str:
    """Encode GeoJSON [lng, lat] coordinates into a Valhalla polyline6 string."""
    def _encode_signed(value: int) -> str:
        val = ~(value << 1) if value < 0 else (value << 1)
        chunks: list[str] = []
        while val >= 0x20:
            chunks.append(chr((0x20 | (val & 0x1F)) + 63))
            val >>= 5
        chunks.append(chr(val + 63))
        return "".join(chunks)

    out: list[str] = []
    prev_lat = 0
    prev_lng = 0
    for pt in coords:
        if len(pt) < 2:
            continue
        lng = int(round(float(pt[0]) * 1e6))
        lat = int(round(float(pt[1]) * 1e6))
        out.append(_encode_signed(lat - prev_lat))
        out.append(_encode_signed(lng - prev_lng))
        prev_lat = lat
        prev_lng = lng
    return "".join(out)


def compute_bbox(coords: list[list[float]]) -> list[float] | None:
    """Return [min_lng, min_lat, max_lng, max_lat] from [lng, lat] coordinates."""
    if not coords:
        return None
    lngs = [c[0] for c in coords]
    lats = [c[1] for c in coords]
    return [
        round(min(lngs), 6),
        round(min(lats), 6),
        round(max(lngs), 6),
        round(max(lats), 6),
    ]


def pad_bbox_km(bbox: list[float], km: float = 2.0) -> list[float]:
    min_lng, min_lat, max_lng, max_lat = bbox
    lat_delta = km / 111.0
    mid_lat = (min_lat + max_lat) / 2.0
    cos_lat = max(0.1, math.cos(math.radians(mid_lat)))
    lng_delta = km / (111.0 * cos_lat)
    return [
        round(max(-180.0, min_lng - lng_delta), 6),
        round(max(-90.0, min_lat - lat_delta), 6),
        round(min(180.0, max_lng + lng_delta), 6),
        round(min(90.0, max_lat + lat_delta), 6),
    ]


def normalize_and_validate_polygon(geojson: dict[str, Any]) -> dict[str, Any]:
    """Validate and normalize a GeoJSON Polygon (auto-closing ring if >= 3 pts)."""
    if not isinstance(geojson, dict):
        raise ValueError("Le polygone doit être un objet GeoJSON.")
    if geojson.get("type") != "Polygon":
        raise ValueError("La géométrie de la zone à éviter doit être de type 'Polygon'.")
    coords = geojson.get("coordinates")
    if not isinstance(coords, list) or not coords:
        raise ValueError("Les coordonnées du polygone sont manquantes.")

    normalized_rings: list[list[list[float]]] = []
    for ring in coords:
        if not isinstance(ring, list) or len(ring) < 3:
            raise ValueError("Chaque anneau du polygone doit contenir au moins 3 points.")
        clean_ring: list[list[float]] = []
        for pt in ring:
            if not isinstance(pt, (list, tuple)) or len(pt) < 2:
                raise ValueError("Chaque point du polygone doit être au format [longitude, latitude].")
            lng = float(pt[0])
            lat = float(pt[1])
            if not (-180.0 <= lng <= 180.0 and -90.0 <= lat <= 90.0):
                raise ValueError("Coordonnées hors limites (lon: [-180,180], lat: [-90,90]).")
            clean_ring.append([lng, lat])
        if clean_ring[0] != clean_ring[-1]:
            clean_ring.append(list(clean_ring[0]))
        if len(clean_ring) < 4:
            raise ValueError("Le polygone doit posséder au moins 3 sommets distincts.")
        normalized_rings.append(clean_ring)

    normalized = {"type": "Polygon", "coordinates": normalized_rings}
    try:
        geom = shape(normalized)
    except Exception as exc:
        raise ValueError(f"Polygone GeoJSON invalide : {exc}") from exc

    if not isinstance(geom, Polygon) or geom.is_empty or geom.area <= 0 or not geom.is_valid:
        raise ValueError("Le polygone GeoJSON est invalide (auto-intersection ou surface nulle).")

    return normalized


def extract_polygon_rings(polygons: list[dict[str, Any]]) -> list[list[list[float]]]:
    """Convert GeoJSON Polygon dicts to Valhalla exclude_polygons outer rings."""
    rings: list[list[list[float]]] = []
    for poly in polygons:
        if not isinstance(poly, dict):
            continue
        coords = poly.get("coordinates")
        if isinstance(coords, list) and coords and isinstance(coords[0], list):
            rings.append([[float(pt[0]), float(pt[1])] for pt in coords[0]])
    return rings


def compile_shapely_polygons(polygons: list[dict[str, Any]]) -> list[Polygon]:
    compiled: list[Polygon] = []
    for poly in polygons:
        if not isinstance(poly, dict):
            continue
        try:
            geom = shape(poly)
            if isinstance(geom, Polygon) and not geom.is_empty:
                compiled.append(geom)
        except Exception:
            continue
    return compiled


def point_in_any_polygon(lat: float, lng: float, polygons: list[dict[str, Any]]) -> bool:
    compiled = compile_shapely_polygons(polygons)
    if not compiled:
        return False
    pt = Point(lng, lat)
    return any(poly.intersects(pt) for poly in compiled)


@dataclass
class SearchArea:
    is_loop: bool
    center_lat: float
    center_lng: float
    radius_m: float
    bbox: list[float]  # [min_lng, min_lat, max_lng, max_lat]
    start_lat: float
    start_lng: float
    end_lat: float
    end_lng: float
    max_focal_sum_m: float

    def contains(self, lat: float, lng: float) -> bool:
        if self.is_loop:
            return haversine_meters(self.center_lat, self.center_lng, lat, lng) <= self.radius_m
        d1 = haversine_meters(self.start_lat, self.start_lng, lat, lng)
        d2 = haversine_meters(self.end_lat, self.end_lng, lat, lng)
        return (d1 + d2) <= self.max_focal_sum_m


def compute_search_area(
    start_lat: float,
    start_lng: float,
    end_lat: float,
    end_lng: float,
    max_distance_km: float | None,
    max_duration_minutes: int | None,
    transport_mode: str,
) -> SearchArea:
    speed = TRANSPORT_AVG_SPEED_KMH.get(transport_mode, 60.0)
    if max_duration_minutes is None:
        d_eff_km = max(5.0, max_distance_km if max_distance_km is not None else 90.0)
    else:
        estimated_stop_min = 45.0 if transport_mode != "bike" else 30.0
        driving_hours = max(0.5, (max_duration_minutes - estimated_stop_min) / 60.0)
        dur_km = speed * driving_hours
        d_eff_km = min(max_distance_km, dur_km) if max_distance_km is not None else dur_km
        d_eff_km = max(5.0, d_eff_km)

    direct_m = haversine_meters(start_lat, start_lng, end_lat, end_lng)
    is_loop = direct_m < LOOP_THRESHOLD_M

    mid_lat = (start_lat + end_lat) / 2.0
    mid_lng = (start_lng + end_lng) / 2.0

    if is_loop:
        radius_km = min(MAX_SEARCH_RADIUS_KM, max(3.0, d_eff_km / 3.2))
        radius_m = radius_km * 1000.0
        bbox = pad_bbox_km([mid_lng, mid_lat, mid_lng, mid_lat], radius_km)
        return SearchArea(
            is_loop=True,
            center_lat=mid_lat,
            center_lng=mid_lng,
            radius_m=radius_m,
            bbox=bbox,
            start_lat=start_lat,
            start_lng=start_lng,
            end_lat=end_lat,
            end_lng=end_lng,
            max_focal_sum_m=radius_m * 2.0,
        )

    # Ellipse around start & end: d(start, p) + d(p, end) <= max_focal_sum_m
    max_focal_sum_km = min(MAX_SEARCH_RADIUS_KM * 2.0, max(direct_m / 1000.0 * 1.15, d_eff_km))
    max_focal_sum_m = max_focal_sum_km * 1000.0
    semi_minor_km = min(
        MAX_SEARCH_RADIUS_KM,
        max(3.0, math.sqrt(max(0.0, (max_focal_sum_km / 2.0) ** 2 - (direct_m / 2000.0) ** 2))),
    )
    base_bbox = [
        min(start_lng, end_lng),
        min(start_lat, end_lat),
        max(start_lng, end_lng),
        max(start_lat, end_lat),
    ]
    bbox = pad_bbox_km(base_bbox, min(MAX_SEARCH_RADIUS_KM, semi_minor_km))
    return SearchArea(
        is_loop=False,
        center_lat=mid_lat,
        center_lng=mid_lng,
        radius_m=semi_minor_km * 1000.0,
        bbox=bbox,
        start_lat=start_lat,
        start_lng=start_lng,
        end_lat=end_lat,
        end_lng=end_lng,
        max_focal_sum_m=max_focal_sum_m,
    )


def tour_length_meters(
    start: tuple[float, float],
    points: list[tuple[float, float]],
    end: tuple[float, float],
) -> float:
    if not points:
        return haversine_meters(start[0], start[1], end[0], end[1])
    total = haversine_meters(start[0], start[1], points[0][0], points[0][1])
    for i in range(len(points) - 1):
        total += haversine_meters(points[i][0], points[i][1], points[i + 1][0], points[i + 1][1])
    total += haversine_meters(points[-1][0], points[-1][1], end[0], end[1])
    return total


def optimize_stop_order(
    start: tuple[float, float],
    points: list[tuple[float, float]],
    end: tuple[float, float],
) -> list[int]:
    """Nearest-neighbor initialization + 2-opt improvement returning ordered indices."""
    n = len(points)
    if n <= 1:
        return list(range(n))

    unvisited = set(range(n))
    order: list[int] = []
    cur = start
    while unvisited:
        nxt = min(unvisited, key=lambda idx: haversine_meters(cur[0], cur[1], points[idx][0], points[idx][1]))
        order.append(nxt)
        unvisited.remove(nxt)
        cur = points[nxt]

    if n >= 3:
        improved = True
        best_dist = tour_length_meters(start, [points[i] for i in order], end)
        iterations = 0
        while improved and iterations < 50:
            improved = False
            iterations += 1
            for i in range(n - 1):
                for j in range(i + 1, n):
                    candidate = order[:i] + list(reversed(order[i : j + 1])) + order[j + 1 :]
                    dist = tour_length_meters(start, [points[k] for k in candidate], end)
                    if dist + 1e-6 < best_dist:
                        order = candidate
                        best_dist = dist
                        improved = True
    return order


def bearing_degrees(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Initial compass bearing in degrees [0, 360) from (lat1, lng1) to (lat2, lng2)."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dlambda = math.radians(lng2 - lng1)
    y = math.sin(dlambda) * math.cos(phi2)
    x = math.cos(phi1) * math.sin(phi2) - math.sin(phi1) * math.cos(phi2) * math.cos(dlambda)
    return (math.degrees(math.atan2(y, x)) + 360.0) % 360.0


def angular_diff_degrees(a: float, b: float) -> float:
    """Smallest angular difference in degrees [0, 180]."""
    diff = abs(a - b) % 360.0
    return 360.0 - diff if diff > 180.0 else diff


def compass_direction_fr(bearing: float) -> str:
    directions = ("Nord", "Nord-Est", "Est", "Sud-Est", "Sud", "Sud-Ouest", "Ouest", "Nord-Ouest")
    idx = int(((bearing % 360.0) + 22.5) // 45.0) % 8
    return directions[idx]


def offset_point_meters(lat: float, lng: float, bearing_deg: float, distance_m: float) -> tuple[float, float]:
    """Move a point by distance_m along bearing_deg (degrees clockwise from north)."""
    delta = distance_m / EARTH_RADIUS_M
    theta = math.radians(bearing_deg)
    phi1 = math.radians(lat)
    lam1 = math.radians(lng)

    sin_phi2 = math.sin(phi1) * math.cos(delta) + math.cos(phi1) * math.sin(delta) * math.cos(theta)
    sin_phi2 = max(-1.0, min(1.0, sin_phi2))
    phi2 = math.asin(sin_phi2)
    lam2 = lam1 + math.atan2(
        math.sin(theta) * math.sin(delta) * math.cos(phi1),
        math.cos(delta) - math.sin(phi1) * sin_phi2,
    )
    return (round(math.degrees(phi2), 6), round(math.degrees(lam2), 6))


def angular_span_degrees(origin: tuple[float, float], points: list[tuple[float, float]]) -> float:
    """Return angular coverage around origin as (360 - max gap) in degrees."""
    if len(points) < 2:
        return 0.0
    bearings = sorted(bearing_degrees(origin[0], origin[1], p[0], p[1]) for p in points)
    max_gap = max(
        (bearings[(i + 1) % len(bearings)] - bearings[i]) % 360.0
        for i in range(len(bearings))
    )
    return round(360.0 - max_gap, 2)


def _two_opt_refine(
    start: tuple[float, float],
    points: list[tuple[float, float]],
    end: tuple[float, float],
    order: list[int],
) -> list[int]:
    n = len(order)
    if n < 3:
        return order
    best_order = list(order)
    best_dist = tour_length_meters(start, [points[i] for i in best_order], end)
    improved = True
    iterations = 0
    while improved and iterations < 50:
        improved = False
        iterations += 1
        for i in range(n - 1):
            for j in range(i + 1, n):
                candidate = best_order[:i] + list(reversed(best_order[i : j + 1])) + best_order[j + 1 :]
                dist = tour_length_meters(start, [points[k] for k in candidate], end)
                if dist + 1e-6 < best_dist:
                    best_order = candidate
                    best_dist = dist
                    improved = True
    return best_order


def order_loop_stops(
    start: tuple[float, float],
    points: list[tuple[float, float]],
) -> list[int]:
    """Order stops around a loop using polar sweep from centroid + 2-opt refinement."""
    n = len(points)
    if n <= 2:
        return list(range(n))

    all_pts = [start, *points]
    c_lat = sum(p[0] for p in all_pts) / len(all_pts)
    c_lng = sum(p[1] for p in all_pts) / len(all_pts)
    start_angle = bearing_degrees(c_lat, c_lng, start[0], start[1])

    indexed_angles = [
        (i, (bearing_degrees(c_lat, c_lng, p[0], p[1]) - start_angle) % 360.0)
        for i, p in enumerate(points)
    ]
    cw_order = [i for i, _ in sorted(indexed_angles, key=lambda pair: pair[1])]
    ccw_order = list(reversed(cw_order))

    cw_len = tour_length_meters(start, [points[i] for i in cw_order], start)
    ccw_len = tour_length_meters(start, [points[i] for i in ccw_order], start)
    initial = cw_order if cw_len <= ccw_len else ccw_order
    return _two_opt_refine(start, points, start, initial)


def select_loop_spread_candidates(
    candidates: list[dict[str, Any]],
    start: tuple[float, float],
    n_stops: int,
) -> list[dict[str, Any]]:
    """Greedily pick up to n_stops candidates spread across distinct compass bearings."""
    if not candidates or n_stops <= 0:
        return []

    target = min(n_stops, len(candidates))
    # Preserve input ranking as quality prior while strongly rewarding angular separation
    meta: list[tuple[dict[str, Any], float, float, float]] = []
    for idx, c in enumerate(candidates):
        lat = float(c["latitude"])
        lng = float(c["longitude"])
        brg = bearing_degrees(start[0], start[1], lat, lng)
        dist = haversine_meters(start[0], start[1], lat, lng)
        rank_bonus = 1.0 - (idx / max(1, len(candidates)))
        meta.append((c, brg, dist, rank_bonus))

    chosen_idx: list[int] = []
    chosen_bearings: list[float] = []

    # First stop: prefer top-ranked candidate at least 2 km away when available
    first = next((i for i, (_, _, d, _) in enumerate(meta) if d >= 2000.0), 0)
    chosen_idx.append(first)
    chosen_bearings.append(meta[first][1])

    # Subsequent stops: prefer >= 35° angular separation and >= 2 km from start
    while len(chosen_idx) < target:
        best_i: int | None = None
        best_score = -1.0
        for i, (_, brg, dist, rank_bonus) in enumerate(meta):
            if i in chosen_idx:
                continue
            min_sep = min(angular_diff_degrees(brg, cb) for cb in chosen_bearings)
            if min_sep < 35.0:
                continue
            dist_bonus = 0.35 if dist >= 2000.0 else 0.0
            score = (min_sep / 180.0) * 1.5 + rank_bonus * 0.8 + dist_bonus
            if score > best_score:
                best_score = score
                best_i = i
        if best_i is None:
            break
        chosen_idx.append(best_i)
        chosen_bearings.append(meta[best_i][1])

    # Fallback: fill remaining slots with best remaining candidates by angle then rank
    while len(chosen_idx) < target:
        best_i = max(
            (i for i in range(len(meta)) if i not in chosen_idx),
            key=lambda i: (
                min(angular_diff_degrees(meta[i][1], cb) for cb in chosen_bearings) / 180.0
                + meta[i][3] * 0.5
            ),
        )
        chosen_idx.append(best_i)
        chosen_bearings.append(meta[best_i][1])

    return [meta[i][0] for i in chosen_idx]


_EXPRESSWAY_NAME_RE = re.compile(r"^(?:A|N|E)\s?\d+\b", re.IGNORECASE)
_EXPRESSWAY_KEYWORDS = (
    "autoroute",
    "rocade",
    "périphérique",
    "peripherique",
    "voie rapide",
    "voie express",
)


def is_expressway_maneuver(maneuver: dict[str, Any]) -> bool:
    """Return True if a Valhalla maneuver belongs to a motorway, ramp, or expressway."""
    if maneuver.get("highway") is True:
        return True
    if maneuver.get("type") in (18, 19, 20, 21, 22):
        return True
    names: list[str] = []
    for key in ("street_names", "begin_street_names"):
        raw = maneuver.get(key)
        if isinstance(raw, list):
            names.extend(str(x).strip() for x in raw if x)
    for name in names:
        if _EXPRESSWAY_NAME_RE.match(name):
            return True
        lower = name.lower()
        if any(kw in lower for kw in _EXPRESSWAY_KEYWORDS):
            return True
    return False


@dataclass
class OverlapAnalysis:
    overlap_meters: float
    non_expressway_meters: float
    worst_leg_index: int | None
    other_leg_index: int | None
    overlap_midpoint: tuple[float, float] | None


def _grid_cell(lat: float, lng: float) -> tuple[int, int]:
    lat_step = 0.00072  # ~80 m
    cos_lat = max(0.2, math.cos(math.radians(lat)))
    lng_step = lat_step / cos_lat
    return (round(lat / lat_step), round(lng / lng_step))


def analyze_non_expressway_overlap(
    raw_valhalla: dict[str, Any],
    anchor_points: list[tuple[float, float]],
    exclusion_radius_m: float = 500.0,
) -> OverlapAnalysis:
    """Detect road backtracking across legs, ignoring expressways and anchor access roads."""
    trip = raw_valhalla.get("trip") if isinstance(raw_valhalla, dict) else None
    legs = (trip or {}).get("legs") or []
    if len(legs) < 2:
        return OverlapAnalysis(0.0, 0.0, None, None, None)

    seen_cells: dict[tuple[int, int], int] = {}
    pair_overlap: dict[tuple[int, int], float] = {}
    pair_points: dict[tuple[int, int], list[tuple[float, float]]] = {}
    overlap_meters = 0.0
    non_expressway_meters = 0.0

    for leg_idx, leg in enumerate(legs):
        shape_str = leg.get("shape")
        if not isinstance(shape_str, str) or not shape_str:
            continue
        try:
            coords = decode_polyline6(shape_str)  # [lng, lat]
        except ValueError:
            continue
        n = len(coords)
        if n < 2:
            continue

        expressway_mask = [False] * n
        for m in leg.get("maneuvers") or []:
            if not isinstance(m, dict) or not is_expressway_maneuver(m):
                continue
            begin = max(0, int(m.get("begin_shape_index") or 0))
            end = min(n - 1, int(m.get("end_shape_index") or 0))
            for k in range(begin, end + 1):
                expressway_mask[k] = True

        leg_new_cells: set[tuple[int, int]] = set()
        for k in range(1, n):
            prev_lng, prev_lat = coords[k - 1]
            cur_lng, cur_lat = coords[k]
            if expressway_mask[k]:
                continue
            if any(
                haversine_meters(cur_lat, cur_lng, alat, alng) <= exclusion_radius_m
                for alat, alng in anchor_points
            ):
                continue

            seg_m = haversine_meters(prev_lat, prev_lng, cur_lat, cur_lng)
            non_expressway_meters += seg_m
            cell = _grid_cell(cur_lat, cur_lng)

            prev_leg = seen_cells.get(cell)
            if prev_leg is None:
                # Check immediate 8-neighborhood to catch opposite carriageway offsets (~80m)
                cx, cy = cell
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        if dx == 0 and dy == 0:
                            continue
                        hit = seen_cells.get((cx + dx, cy + dy))
                        if hit is not None:
                            prev_leg = hit
                            break
                    if prev_leg is not None:
                        break

            if prev_leg is not None and prev_leg < leg_idx:
                overlap_meters += seg_m
                pair = (prev_leg, leg_idx)
                pair_overlap[pair] = pair_overlap.get(pair, 0.0) + seg_m
                pair_points.setdefault(pair, []).append((cur_lat, cur_lng))
            else:
                leg_new_cells.add(cell)

        for cell in leg_new_cells:
            seen_cells.setdefault(cell, leg_idx)

    if not pair_overlap:
        return OverlapAnalysis(0.0, round(non_expressway_meters, 1), None, None, None)

    worst_pair = max(pair_overlap, key=lambda p: pair_overlap[p])
    pts = pair_points.get(worst_pair) or []
    midpoint: tuple[float, float] | None = None
    if pts:
        sorted_lats = sorted(p[0] for p in pts)
        sorted_lngs = sorted(p[1] for p in pts)
        midpoint = (sorted_lats[len(sorted_lats) // 2], sorted_lngs[len(sorted_lngs) // 2])

    return OverlapAnalysis(
        overlap_meters=round(overlap_meters, 1),
        non_expressway_meters=round(non_expressway_meters, 1),
        worst_leg_index=worst_pair[1],
        other_leg_index=worst_pair[0],
        overlap_midpoint=midpoint,
    )


def slugify(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", normalized.lower()).strip("-")
    return slug[:60] or "roadtrip"
