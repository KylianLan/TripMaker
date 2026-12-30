from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Any

import httpx

from app.core.config import settings
from app.core.gpu_queue import gpu_semaphore
from app.schemas.llm_output import LLMAlternativeStopOutput, LLMStopChoice, LLMTripOutput
from app.services.geo_utils import (
    LOOP_THRESHOLD_M,
    bearing_degrees,
    compass_direction_fr,
    haversine_meters,
    optimize_stop_order,
    order_loop_stops,
    select_loop_spread_candidates,
    tour_length_meters,
)

from app.services.overpass_service import THEME_LABELS_FR

logger = logging.getLogger(__name__)


@dataclass
class TripSelectionResult:
    title: str
    summary: str
    stops: list[LLMStopChoice]
    model_used: str


def _target_stop_count(max_duration_minutes: int, transport_mode: str, is_loop: bool = False) -> int:
    min_stops = 3 if is_loop else 2
    if transport_mode == "bike":
        return max(min_stops, min(6, max_duration_minutes // 60))
    return max(min_stops, min(8, max_duration_minutes // 50))


def _default_story(poi: dict[str, Any]) -> str:
    cat_labels = {
        "viewpoint": "un point de vue remarquable",
        "castle": "un château chargé d'histoire",
        "waterfall": "une cascade naturelle",
        "museum": "un musée incontournable",
        "monument": "un monument emblématique",
        "volcano": "un site volcanique spectaculaire",
        "gorge": "des gorges impressionnantes",
        "peak": "un sommet panoramique",
        "ridge": "une crête offrant un beau panorama",
        "saddle": "un col apprécié pour ses vues",
        "mountain_pass": "un col apprécié pour ses panoramas",
        "ruins": "des vestiges historiques",
        "village": "un village pittoresque",
        "town": "une petite ville pleine de charme",
        "city": "une grande ville dynamique",
        "forest": "un espace boisé idéal pour se ressourcer",
        "nature_reserve": "une réserve naturelle préservée",
        "beach": "une plage agréable",
        "cliff": "des falaises remarquables",
        "cape": "un cap panoramique",
        "bay": "une baie ouverte sur le littoral",
        "lighthouse": "un phare emblématique",
        "marina": "un port de plaisance animé",
        "lake": "un lac propice à la détente",
        "spring": "une source naturelle",
        "abbey": "une abbaye au patrimoine remarquable",
        "cathedral": "une cathédrale impressionnante",
        "memorial": "un site de mémoire",
        "fort": "un site fortifié",
        "archaeological_site": "un site archéologique",
        "cave_entrance": "une curiosité souterraine",
        "manor": "une demeure historique",
    }
    desc = cat_labels.get(str(poi.get("category", "")), "un lieu d'intérêt")
    return f"Étape à {poi['name']}, {desc} idéal pour faire une pause."


def _heuristic_trip_selection(
    candidates: list[dict[str, Any]],
    start: tuple[float, float],
    end: tuple[float, float],
    start_label: str,
    end_label: str,
    transport_mode: str,
    max_duration_minutes: int,
    themes: list[str] | None = None,
) -> TripSelectionResult:
    is_loop = haversine_meters(start[0], start[1], end[0], end[1]) < LOOP_THRESHOLD_M
    n_stops = min(len(candidates), _target_stop_count(max_duration_minutes, transport_mode, is_loop=is_loop))
    if is_loop:
        chosen = select_loop_spread_candidates(candidates, start, n_stops)
        order = order_loop_stops(
            start,
            [(float(c["latitude"]), float(c["longitude"])) for c in chosen],
        )
    else:
        chosen = candidates[:n_stops]
        order = optimize_stop_order(
            start,
            [(float(c["latitude"]), float(c["longitude"])) for c in chosen],
            end,
        )
    ordered = [chosen[i] for i in order]
    duration = 30 if transport_mode != "bike" else 20

    mode_fr = {"car": "voiture", "motorcycle": "moto", "bike": "vélo"}.get(transport_mode, transport_mode)
    if is_loop or start_label.strip().lower() == end_label.strip().lower():
        title = f"Boucle autour de {start_label}"
    else:
        title = f"Escapade {start_label} → {end_label}"
    theme_labels = [THEME_LABELS_FR[t] for t in (themes or []) if t in THEME_LABELS_FR]
    theme_suffix = f" ({', '.join(theme_labels)})" if theme_labels else ""
    summary = (
        f"Itinéraire en {mode_fr}{theme_suffix} sélectionnant {len(ordered)} étape(s) "
        f"d'intérêt autour de votre parcours."
    )

    stops = [
        LLMStopChoice(
            poi_id=int(p["id"]),
            ai_story=_default_story(p),
            suggested_duration_minutes=duration,
        )
        for p in ordered
    ]
    return TripSelectionResult(title=title[:180], summary=summary[:800], stops=stops, model_used="heuristic")


def _validate_and_order_selection(
    output: LLMTripOutput,
    candidates: list[dict[str, Any]],
    start: tuple[float, float],
    end: tuple[float, float],
    transport_mode: str = "car",
) -> list[LLMStopChoice]:
    by_id = {int(c["id"]): c for c in candidates}
    deduped: list[LLMStopChoice] = []
    seen: set[int] = set()
    for stop in output.stops:
        if stop.poi_id in by_id and stop.poi_id not in seen:
            seen.add(stop.poi_id)
            deduped.append(stop)
    if not deduped:
        return []

    is_loop = haversine_meters(start[0], start[1], end[0], end[1]) < LOOP_THRESHOLD_M
    if is_loop and len(deduped) < 2 and len(candidates) >= 2:
        desired = min(3, len(candidates))
        duration = 30 if transport_mode != "bike" else 20
        spread = select_loop_spread_candidates(candidates, start, desired)
        for cand in spread:
            cid = int(cand["id"])
            if cid not in seen:
                deduped.append(
                    LLMStopChoice(
                        poi_id=cid,
                        ai_story=_default_story(cand),
                        suggested_duration_minutes=duration,
                    )
                )
                seen.add(cid)
            if len(deduped) >= desired:
                break

    if len(deduped) >= 2:
        pts = [(float(by_id[s.poi_id]["latitude"]), float(by_id[s.poi_id]["longitude"])) for s in deduped]
        if is_loop:
            opt_order = order_loop_stops(start, pts)
            deduped = [deduped[i] for i in opt_order]
        else:
            llm_len = tour_length_meters(start, pts, end)
            opt_order = optimize_stop_order(start, pts, end)
            opt_pts = [pts[i] for i in opt_order]
            opt_len = tour_length_meters(start, opt_pts, end)
            if opt_len > 0 and llm_len > 1.3 * opt_len:
                logger.info("Reordering LLM stops with NN+2-opt (%.0fm -> %.0fm)", llm_len, opt_len)
                deduped = [deduped[i] for i in opt_order]

    return deduped


def _build_prompt(
    candidates: list[dict[str, Any]],
    start: tuple[float, float],
    end: tuple[float, float],
    start_label: str,
    end_label: str,
    transport_mode: str,
    max_distance_km: float,
    max_duration_minutes: int,
    n_stops: int,
    themes: list[str] | None = None,
) -> str:
    mode_fr = {"car": "voiture", "motorcycle": "moto", "bike": "vélo"}.get(transport_mode, transport_mode)
    is_loop = haversine_meters(start[0], start[1], end[0], end[1]) < LOOP_THRESHOLD_M
    lines = []
    for c in candidates:
        clat = float(c["latitude"])
        clng = float(c["longitude"])
        extra = ""
        if is_loop:
            brg = bearing_degrees(start[0], start[1], clat, clng)
            dist_km = haversine_meters(start[0], start[1], clat, clng) / 1000.0
            extra = f" | {compass_direction_fr(brg)}, {dist_km:.0f} km"
        lines.append(
            f"- poi_id={c['id']} | {c['name']} ({c['category']}) "
            f"| lat={clat:.5f}, lng={clng:.5f}{extra}"
        )
    poi_block = "\n".join(lines)
    loop_rule = ""
    if is_loop:
        loop_rule = (
            "C'est une BOUCLE (départ et arrivée identiques) : choisis des étapes réparties dans des "
            "directions différentes autour du départ afin de former un vrai circuit circulaire et "
            "d'éviter de repasser par la même route à l'aller et au retour.\n"
        )
    theme_labels = [THEME_LABELS_FR[t] for t in (themes or []) if t in THEME_LABELS_FR]
    theme_rule = ""
    if theme_labels:
        theme_rule = (
            f"Thèmes souhaités : {', '.join(theme_labels)}. Privilégie les étapes qui correspondent "
            f"à ces ambiances et reflète ces thèmes dans le titre, le résumé et les récits.\n"
        )
    return (
        f"Tu es un guide touristique français expert en mini roadtrips.\n"
        f"Conçois un itinéraire en {mode_fr} de « {start_label} » à « {end_label} ».\n"
        f"{loop_rule}"
        f"{theme_rule}"
        f"Contraintes : distance max {max_distance_km:.0f} km, durée totale max {max_duration_minutes} minutes.\n"
        f"Sélectionne environ {n_stops} étapes UNIQUEMENT parmi les POI réels ci-dessous, dans un ordre géographique logique.\n"
        f"N'invente aucun lieu et utilise les poi_id exacts.\n"
        f"Rédige un titre accrocheur, un court résumé en français et pour chaque étape un récit court (1-2 phrases) et une durée d'arrêt conseillée (10-180 min).\n\n"
        f"POI candidats :\n{poi_block}\n"
    )


async def _call_ollama_chat(prompt: str, json_schema: dict[str, Any]) -> dict[str, Any]:
    async with gpu_semaphore:
        async with httpx.AsyncClient(timeout=settings.OLLAMA_TIMEOUT) as client:
            resp = await client.post(
                f"{settings.OLLAMA_BASE_URL.rstrip('/')}/api/chat",
                json={
                    "model": settings.OLLAMA_MODEL,
                    "messages": [{"role": "user", "content": prompt}],
                    "format": json_schema,
                    "stream": False,
                    "options": {"temperature": 0.4, "num_ctx": 4096},
                },
            )
            resp.raise_for_status()
            return resp.json()


async def select_trip_stops(
    candidates: list[dict[str, Any]],
    start: tuple[float, float],
    end: tuple[float, float],
    start_label: str,
    end_label: str,
    transport_mode: str,
    max_distance_km: float,
    max_duration_minutes: int,
    themes: list[str] | None = None,
) -> TripSelectionResult:
    if not candidates:
        raise ValueError("Aucun point d'intérêt disponible pour composer ce voyage.")

    is_loop = haversine_meters(start[0], start[1], end[0], end[1]) < LOOP_THRESHOLD_M
    n_stops = min(len(candidates), _target_stop_count(max_duration_minutes, transport_mode, is_loop=is_loop))
    prompt = _build_prompt(
        candidates, start, end, start_label, end_label, transport_mode, max_distance_km, max_duration_minutes, n_stops, themes=themes
    )

    try:
        raw = await _call_ollama_chat(prompt, LLMTripOutput.model_json_schema())
        content = (raw.get("message") or {}).get("content") or ""
        parsed = LLMTripOutput.model_validate(json.loads(content))
        validated_stops = _validate_and_order_selection(parsed, candidates, start, end, transport_mode=transport_mode)
        if not validated_stops:
            raise ValueError("Le LLM n'a retourné aucun poi_id valide.")
        return TripSelectionResult(
            title=parsed.title.strip()[:180],
            summary=parsed.summary.strip()[:800],
            stops=validated_stops,
            model_used=settings.OLLAMA_MODEL,
        )
    except Exception as exc:
        logger.warning("Ollama trip selection failed, falling back to heuristic: %s", exc)
        return _heuristic_trip_selection(
            candidates=candidates,
            start=start,
            end=end,
            start_label=start_label,
            end_label=end_label,
            transport_mode=transport_mode,
            max_duration_minutes=max_duration_minutes,
            themes=themes,
        )


async def pick_alternative_stop(
    candidates: list[dict[str, Any]],
    current_stop_name: str,
    transport_mode: str,
) -> tuple[LLMStopChoice, str]:
    """Select one replacement POI via Ollama with deterministic heuristic fallback."""
    if not candidates:
        raise ValueError("Aucun point d'intérêt alternatif trouvé à proximité.")

    mode_fr = {"car": "voiture", "motorcycle": "moto", "bike": "vélo"}.get(transport_mode, transport_mode)
    lines = [
        f"- poi_id={c['id']} | {c['name']} ({c['category']})"
        for c in candidates[:20]
    ]
    prompt = (
        f"Tu es un guide touristique français. L'utilisateur souhaite remplacer l'étape « {current_stop_name} » "
        f"de son roadtrip en {mode_fr}.\n"
        f"Choisis la meilleure alternative parmi les POI réels ci-dessous (utilise un poi_id exact) et rédige un court récit en français.\n\n"
        + "\n".join(lines)
    )
    by_id = {int(c["id"]): c for c in candidates}

    try:
        raw = await _call_ollama_chat(prompt, LLMAlternativeStopOutput.model_json_schema())
        content = (raw.get("message") or {}).get("content") or ""
        parsed = LLMAlternativeStopOutput.model_validate(json.loads(content))
        if parsed.poi_id not in by_id:
            raise ValueError("poi_id alternatif inconnu")
        return (
            LLMStopChoice(
                poi_id=parsed.poi_id,
                ai_story=parsed.ai_story.strip()[:600],
                suggested_duration_minutes=parsed.suggested_duration_minutes,
            ),
            settings.OLLAMA_MODEL,
        )
    except Exception as exc:
        logger.warning("Ollama alternative stop failed, falling back to heuristic: %s", exc)
        best = candidates[0]
        return (
            LLMStopChoice(
                poi_id=int(best["id"]),
                ai_story=_default_story(best),
                suggested_duration_minutes=30 if transport_mode != "bike" else 20,
            ),
            "heuristic",
        )
