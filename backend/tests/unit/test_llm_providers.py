from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.schemas.llm_output import LLMTripOutput
from app.services.ollama_service import (
    LLMConfig,
    _build_prompt,
    _call_llm,
    _call_openai_compat_chat,
    _strip_json_fences,
    resolve_llm_config,
)


def test_resolve_llm_config_user_overrides_default():
    user = SimpleNamespace(
        llm_provider="gemini",
        llm_api_key="AIzaTestKey12345",
        llm_model="",
        llm_base_url=None,
    )
    cfg = resolve_llm_config(user)
    assert cfg.provider == "gemini"
    assert cfg.api_key == "AIzaTestKey12345"
    assert cfg.model == "gemini-2.5-flash"
    assert "generativelanguage.googleapis.com" in cfg.base_url


def test_resolve_llm_config_falls_back_to_ollama_without_key():
    user = SimpleNamespace(
        llm_provider="gemini",
        llm_api_key=None,
        llm_model="gemini-2.5-pro",
        llm_base_url=None,
    )
    cfg = resolve_llm_config(user)
    assert cfg.provider == "ollama"


def test_strip_json_fences():
    assert _strip_json_fences('```json\n{"a": 1}\n```') == '{"a": 1}'
    assert _strip_json_fences('{"a": 1}') == '{"a": 1}'


@pytest.mark.asyncio
async def test_call_openai_compat_chat_parses_content():
    captured: dict = {}
    mock_resp = MagicMock()
    mock_resp.raise_for_status.return_value = None
    mock_resp.json.return_value = {
        "choices": [{"message": {"content": '```json\n{"title":"T","summary":"S","stops":[]}\n```'}}]
    }

    async def fake_post(url, headers=None, json=None):
        captured["url"] = url
        captured["headers"] = headers
        captured["body"] = json
        return mock_resp

    mock_client = AsyncMock()
    mock_client.post.side_effect = fake_post
    mock_cm = AsyncMock()
    mock_cm.__aenter__.return_value = mock_client
    mock_cm.__aexit__.return_value = False

    cfg = LLMConfig(
        provider="gemini",
        model="gemini-2.5-flash",
        api_key="AIzaTestKey",
        base_url="https://generativelanguage.googleapis.com/v1beta/openai",
    )
    with patch("app.services.ollama_service.httpx.AsyncClient", return_value=mock_cm):
        out = await _call_openai_compat_chat("Prompt test", LLMTripOutput.model_json_schema(), cfg)

    assert json.loads(out)["title"] == "T"
    assert captured["url"] == "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
    assert captured["headers"]["Authorization"] == "Bearer AIzaTestKey"


@pytest.mark.asyncio
async def test_call_llm_falls_back_to_ollama_on_external_error():
    cfg = LLMConfig(
        provider="grok",
        model="grok-3-mini",
        api_key="xai-bad",
        base_url="https://api.x.ai/v1",
    )
    with (
        patch("app.services.ollama_service._call_openai_compat_chat", new=AsyncMock(side_effect=RuntimeError("401"))),
        patch(
            "app.services.ollama_service._call_ollama_chat",
            new=AsyncMock(return_value={"message": {"content": '{"title":"OK"}'}}),
        ) as mock_ollama,
    ):
        content, model_used = await _call_llm("Prompt", {"type": "object"}, llm_config=cfg)

    assert mock_ollama.called
    assert content == '{"title":"OK"}'
    assert "grok" not in model_used


def test_build_prompt_includes_custom_stops():
    cands = [{"id": 1, "name": "Château", "category": "castle", "latitude": 49.3, "longitude": 1.0}]
    prompt = _build_prompt(
        candidates=cands,
        start=(49.29, 1.01),
        end=(49.29, 1.01),
        start_label="Elbeuf",
        end_label="Elbeuf",
        transport_mode="car",
        max_distance_km=120,
        max_duration_minutes=240,
        n_stops=4,
        custom_stops=[{"label": "Étretat", "latitude": 49.707, "longitude": 0.203}],
    )
    assert "Points de passage imposés" in prompt
    assert "Étretat" in prompt
