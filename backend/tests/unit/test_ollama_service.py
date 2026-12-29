from __future__ import annotations

import json
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from app.schemas.llm_output import LLMStopChoice, LLMTripOutput
from app.services.ollama_service import (
    _validate_and_order_selection,
    pick_alternative_stop,
    select_trip_stops,
)


def _candidates():
    return [
        {"id": 1, "name": "Point Far East", "category": "viewpoint", "latitude": 45.77, "longitude": 3.50},
        {"id": 2, "name": "Point Near East", "category": "castle", "latitude": 45.77, "longitude": 3.05},
        {"id": 3, "name": "Point Mid East", "category": "waterfall", "latitude": 45.77, "longitude": 3.25},
        {"id": 4, "name": "Point Far West", "category": "peak", "latitude": 45.77, "longitude": 2.50},
    ]


def test_validate_selection_filters_hallucinated_and_deduplicates():
    cands = _candidates()
    output = LLMTripOutput(
        title="Test",
        summary="Resume",
        stops=[
            LLMStopChoice(poi_id=999, ai_story="Hallucinated", suggested_duration_minutes=30),
            LLMStopChoice(poi_id=1, ai_story="Real 1", suggested_duration_minutes=30),
            LLMStopChoice(poi_id=1, ai_story="Duplicate 1", suggested_duration_minutes=30),
            LLMStopChoice(poi_id=4, ai_story="Real 4", suggested_duration_minutes=30),
            LLMStopChoice(poi_id=2, ai_story="Real 2", suggested_duration_minutes=30),
        ],
    )
    validated = _validate_and_order_selection(output, cands, (45.77, 3.00), (45.77, 3.00))
    ids = [s.poi_id for s in validated]
    assert 999 not in ids
    assert sorted(ids) == [1, 2, 4]


async def test_select_trip_stops_fallback_on_ollama_error():
    cands = _candidates()
    with patch(
        "app.services.ollama_service._call_ollama_chat",
        new=AsyncMock(side_effect=httpx.ConnectError("Ollama down")),
    ):
        result = await select_trip_stops(
            candidates=cands,
            start=(45.77, 3.00),
            end=(45.77, 3.00),
            start_label="Clermont-Ferrand",
            end_label="Clermont-Ferrand",
            transport_mode="car",
            max_distance_km=80,
            max_duration_minutes=180,
        )
    assert result.model_used == "heuristic"
    assert len(result.stops) >= 2
    assert all(s.poi_id in {1, 2, 3, 4} for s in result.stops)


async def test_select_trip_stops_uses_llm_when_valid():
    cands = _candidates()
    fake_payload = {
        "message": {
            "content": json.dumps(
                {
                    "title": "Boucle Volcanique",
                    "summary": "Un superbe parcours.",
                    "stops": [
                        {"poi_id": 2, "ai_story": "Beau château.", "suggested_duration_minutes": 40},
                        {"poi_id": 3, "ai_story": "Belle cascade.", "suggested_duration_minutes": 30},
                    ],
                }
            )
        }
    }
    with patch("app.services.ollama_service._call_ollama_chat", new=AsyncMock(return_value=fake_payload)):
        result = await select_trip_stops(
            candidates=cands,
            start=(45.77, 3.00),
            end=(45.77, 3.00),
            start_label="Clermont-Ferrand",
            end_label="Clermont-Ferrand",
            transport_mode="motorcycle",
            max_distance_km=80,
            max_duration_minutes=180,
        )
    assert result.title == "Boucle Volcanique"
    assert [s.poi_id for s in result.stops] == [2, 3]
    assert result.model_used != "heuristic"


async def test_pick_alternative_stop_fallback():
    cands = _candidates()
    with patch(
        "app.services.ollama_service._call_ollama_chat",
        new=AsyncMock(side_effect=RuntimeError("timeout")),
    ):
        choice, model = await pick_alternative_stop(cands, "Ancienne étape", "bike")
    assert model == "heuristic"
    assert choice.poi_id == cands[0]["id"]
