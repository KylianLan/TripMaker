from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass
from typing import Any

from shapely.geometry import Point, Polygon, shape

EARTH_RADIUS_M = 6371000.0
LOOP_THRESHOLD_M = 200.0
MAX_SEARCH_RADIUS_KM = 60.0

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
    max_distance_km: float,
    max_duration_minutes: int,
    transport_mode: str,
) -> SearchArea:
    speed = TRANSPORT_AVG_SPEED_KMH.get(transport_mode, 60.0)
    estimated_stop_min = 45.0 if transport_mode != "bike" else 30.0
    driving_hours = max(0.5, (max_duration_minutes - estimated_stop_min) / 60.0)
    d_eff_km = min(max_distance_km, speed * driving_hours)
    d_eff_km = max(5.0, d_eff_km)

    direct_m = haversine_meters(start_lat, start_lng, end_lat, end_lng)
    is_loop = direct_m < LOOP_THRESHOLD_M

    mid_lat = (start_lat + end_lat) / 2.0
    mid_lng = (start_lng + end_lng) / 2.0

    if is_loop:
        radius_km = min(MAX_SEARCH_RADIUS_KM, max(3.0, d_eff_km / 2.5))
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


def slugify(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", normalized.lower()).strip("-")
    return slug[:60] or "roadtrip"
