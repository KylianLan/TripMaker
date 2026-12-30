from __future__ import annotations

from app.models.poi import POI
from app.services.ollama_service import _build_prompt
from app.services.overpass_service import _build_overpass_query, _classify_osm_tags, _score_poi


def test_classify_osm_tags_for_themes():
    assert _classify_osm_tags({"landuse": "forest", "name": "Forêt de la Londe"}) == "forest"
    assert _classify_osm_tags({"natural": "wood", "name": "Bois"}) == "forest"
    assert _classify_osm_tags({"leisure": "nature_reserve", "name": "Réserve"}) == "nature_reserve"
    assert _classify_osm_tags({"natural": "beach", "name": "Plage d'Étretat"}) == "beach"
    assert _classify_osm_tags({"natural": "cliff", "name": "Falaises"}) == "cliff"
    assert _classify_osm_tags({"man_made": "lighthouse", "name": "Phare"}) == "lighthouse"
    assert _classify_osm_tags({"leisure": "marina", "name": "Port"}) == "marina"
    assert _classify_osm_tags({"place": "city", "name": "Rouen"}) == "city"
    assert _classify_osm_tags({"place": "town", "name": "Elbeuf"}) == "town"
    assert _classify_osm_tags({"place": "hamlet", "name": "Hameau"}) == "village"
    assert _classify_osm_tags({"natural": "water", "name": "Lac"}) == "lake"
    assert _classify_osm_tags({"historic": "abbey", "name": "Abbaye de Jumièges"}) == "abbey"
    assert _classify_osm_tags({"man_made": "windmill", "name": "Moulin"}) == "monument"


def test_score_poi_boosts_matching_theme():
    forest_poi = POI(osm_type="way", osm_id=1, name="Forêt", category="forest", latitude=49.3, longitude=1.0, osm_tags={})
    city_poi = POI(osm_type="node", osm_id=2, name="Ville", category="city", latitude=49.4, longitude=1.1, osm_tags={})

    base_forest = _score_poi(forest_poi, "car")
    themed_forest = _score_poi(forest_poi, "car", themes=["forest"])
    assert themed_forest == base_forest + 5.0

    base_city = _score_poi(city_poi, "car")
    penalized_city = _score_poi(city_poi, "car", themes=["forest", "villages"])
    assert penalized_city < base_city

    boosted_city = _score_poi(city_poi, "car", themes=["big_cities"])
    assert boosted_city == base_city + 5.0


def test_build_overpass_query_includes_theme_clauses():
    q = _build_overpass_query([0.8, 49.1, 1.3, 49.5], themes=["forest", "sea"])
    assert '"landuse"="forest"' in q
    assert '"leisure"="nature_reserve"' in q
    assert '"man_made"="lighthouse"' in q
    assert '"^(beach|cliff|cape|bay)$"' in q


def test_ollama_prompt_mentions_selected_themes():
    cands = [{"id": 1, "name": "Forêt de Roumare", "category": "forest", "latitude": 49.45, "longitude": 1.0}]
    prompt = _build_prompt(
        candidates=cands,
        start=(49.29, 0.98),
        end=(49.29, 0.98),
        start_label="Elbeuf",
        end_label="Elbeuf",
        transport_mode="car",
        max_distance_km=80,
        max_duration_minutes=180,
        n_stops=3,
        themes=["forest", "villages"],
    )
    assert "Forêt" in prompt
    assert "Villages" in prompt
    assert "Thèmes souhaités" in prompt
