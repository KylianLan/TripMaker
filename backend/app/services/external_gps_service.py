from __future__ import annotations

from typing import Any
from urllib.parse import quote, urlencode

from app.schemas.trip import ExternalGpsLinks

_GOOGLE_TRAVEL_MODES = {
    "car": "driving",
    "motorcycle": "driving",
    "bike": "bicycling",
}

_APPLE_DIRFLG = {
    "car": "d",
    "motorcycle": "d",
    "bike": "w",
}


def build_external_gps_links(trip: Any) -> ExternalGpsLinks:
    stops = sorted(trip.stops, key=lambda s: s.position)
    start_lat = float(trip.start_lat)
    start_lng = float(trip.start_lng)
    end_lat = float(trip.end_lat)
    end_lng = float(trip.end_lng)

    # Google Maps supports at most 9 waypoints in URL dir mode
    gmaps_waypoints = stops[:9]
    params: dict[str, str] = {
        "api": "1",
        "origin": f"{start_lat:.6f},{start_lng:.6f}",
        "destination": f"{end_lat:.6f},{end_lng:.6f}",
        "travelmode": _GOOGLE_TRAVEL_MODES.get(trip.transport_mode, "driving"),
    }
    if gmaps_waypoints:
        params["waypoints"] = "|".join(
            f"{float(s.latitude):.6f},{float(s.longitude):.6f}" for s in gmaps_waypoints
        )
    google_maps_url = f"https://www.google.com/maps/dir/?{urlencode(params, safe=',|')}"

    # Target point for single-point deep links (first stop if any, else destination)
    if stops:
        target_lat = float(stops[0].latitude)
        target_lng = float(stops[0].longitude)
        target_name = stops[0].name
    else:
        target_lat = end_lat
        target_lng = end_lng
        target_name = trip.end_label

    waze_url = f"https://waze.com/ul?ll={target_lat:.6f},{target_lng:.6f}&navigate=yes"
    geo_uri = (
        f"geo:{target_lat:.6f},{target_lng:.6f}"
        f"?q={target_lat:.6f},{target_lng:.6f}({quote(target_name)})"
    )
    osmand_url = f"https://osmand.net/map/?pin={target_lat:.6f},{target_lng:.6f}"
    apple_maps_url = (
        f"https://maps.apple.com/?saddr={start_lat:.6f},{start_lng:.6f}"
        f"&daddr={end_lat:.6f},{end_lng:.6f}"
        f"&dirflg={_APPLE_DIRFLG.get(trip.transport_mode, 'd')}"
    )

    return ExternalGpsLinks(
        gpx_download_url=f"/api/v1/trips/{trip.id}/export/gpx",
        google_maps_url=google_maps_url,
        waze_url=waze_url,
        geo_uri=geo_uri,
        osmand_url=osmand_url,
        apple_maps_url=apple_maps_url,
    )
