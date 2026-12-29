from __future__ import annotations

import json
from typing import Any

import gpxpy
import gpxpy.gpx


def build_gpx(trip: Any) -> str:
    """Build a standard GPX XML string with waypoints (start, stops, end) and track."""
    gpx = gpxpy.gpx.GPX()
    gpx.name = trip.title
    gpx.description = trip.summary or ""
    gpx.creator = "TripMaker"

    # Start waypoint
    gpx.waypoints.append(
        gpxpy.gpx.GPXWaypoint(
            latitude=float(trip.start_lat),
            longitude=float(trip.start_lng),
            name=f"Départ — {trip.start_label}",
            symbol="Flag, Green",
        )
    )

    # Intermediate stops
    stops = sorted(trip.stops, key=lambda s: s.position)
    for stop in stops:
        desc_parts = [p for p in [stop.category, stop.ai_story, stop.wikipedia_url] if p]
        gpx.waypoints.append(
            gpxpy.gpx.GPXWaypoint(
                latitude=float(stop.latitude),
                longitude=float(stop.longitude),
                name=f"{stop.position}. {stop.name}",
                description="\n".join(desc_parts) if desc_parts else None,
                type=stop.category,
            )
        )

    # End waypoint
    gpx.waypoints.append(
        gpxpy.gpx.GPXWaypoint(
            latitude=float(trip.end_lat),
            longitude=float(trip.end_lng),
            name=f"Arrivée — {trip.end_label}",
            symbol="Flag, Red",
        )
    )

    # Track from route_geojson
    route_data: dict[str, Any] | None = None
    if trip.route_geojson:
        try:
            route_data = json.loads(trip.route_geojson) if isinstance(trip.route_geojson, str) else trip.route_geojson
        except Exception:
            route_data = None

    gpx_track = gpxpy.gpx.GPXTrack(name=trip.title)
    gpx_segment = gpxpy.gpx.GPXTrackSegment()

    coords: list[list[float]] = []
    if isinstance(route_data, dict):
        if route_data.get("type") == "LineString":
            coords = route_data.get("coordinates") or []
        elif route_data.get("type") == "Feature" and isinstance(route_data.get("geometry"), dict):
            coords = route_data["geometry"].get("coordinates") or []

    if coords:
        for pt in coords:
            if len(pt) >= 2:
                gpx_segment.points.append(
                    gpxpy.gpx.GPXTrackPoint(latitude=float(pt[1]), longitude=float(pt[0]))
                )
    else:
        # Fallback connecting start -> stops -> end
        gpx_segment.points.append(gpxpy.gpx.GPXTrackPoint(float(trip.start_lat), float(trip.start_lng)))
        for stop in stops:
            gpx_segment.points.append(gpxpy.gpx.GPXTrackPoint(float(stop.latitude), float(stop.longitude)))
        gpx_segment.points.append(gpxpy.gpx.GPXTrackPoint(float(trip.end_lat), float(trip.end_lng)))

    gpx_track.segments.append(gpx_segment)
    gpx.tracks.append(gpx_track)

    return gpx.to_xml()
