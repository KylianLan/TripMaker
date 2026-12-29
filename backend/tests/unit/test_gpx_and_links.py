from __future__ import annotations

import json
from types import SimpleNamespace

from app.services.external_gps_service import build_external_gps_links
from app.services.gpx_service import build_gpx


def _fake_trip(num_stops: int = 2, transport_mode: str = "car"):
    stops = [
        SimpleNamespace(
            id=i + 1,
            position=i + 1,
            name=f"Étape {i + 1}",
            category="viewpoint",
            latitude=45.77 + i * 0.01,
            longitude=2.96 + i * 0.01,
            ai_story=f"Vue superbe #{i + 1}",
            wikipedia_url="https://fr.wikipedia.org/wiki/Puy_de_Dôme",
        )
        for i in range(num_stops)
    ]
    return SimpleNamespace(
        id=42,
        title="Boucle des Puys",
        summary="Belle escapade",
        transport_mode=transport_mode,
        start_label="Clermont-Ferrand",
        start_lat=45.777222,
        start_lng=3.087025,
        end_label="Clermont-Ferrand",
        end_lat=45.777222,
        end_lng=3.087025,
        stops=stops,
        route_geojson=json.dumps(
            {
                "type": "LineString",
                "coordinates": [[3.087025, 45.777222], [2.964201, 45.772011], [3.087025, 45.777222]],
            }
        ),
    )


def test_build_gpx_xml():
    trip = _fake_trip(num_stops=2)
    xml = build_gpx(trip)
    assert "<?xml" in xml
    assert "<wpt" in xml
    assert "<trk>" in xml
    assert "<trkseg>" in xml
    assert "<trkpt" in xml
    assert "Boucle des Puys" in xml
    assert "Étape 1" in xml
    assert "Étape 2" in xml


def test_external_gps_links_caps_google_waypoints():
    trip = _fake_trip(num_stops=12, transport_mode="car")
    links = build_external_gps_links(trip)
    assert links.gpx_download_url == "/api/v1/trips/42/export/gpx"
    assert "travelmode=driving" in links.google_maps_url
    # 9 waypoints joined by 8 '|' separators
    waypoints_part = links.google_maps_url.split("waypoints=")[1].split("&")[0]
    assert len(waypoints_part.split("|")) == 9
    assert "waze.com/ul" in links.waze_url
    assert links.geo_uri.startswith("geo:")
    assert "osmand.net/map/" in links.osmand_url
    assert "maps.apple.com/" in links.apple_maps_url

    bike_links = build_external_gps_links(_fake_trip(num_stops=2, transport_mode="bike"))
    assert "travelmode=bicycling" in bike_links.google_maps_url
