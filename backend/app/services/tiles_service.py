from __future__ import annotations

import asyncio
import logging
import shutil
import time
from pathlib import Path
from typing import Any

import httpx

from app.core.config import settings
from app.core.security import ensure_utc
from app.services.geo_utils import pad_bbox_km

logger = logging.getLogger(__name__)

_BUILD_CACHE_TTL_SEC = 6 * 3600
_cached_source_url: tuple[float, str] | None = None


class TilesUnavailableError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def _resolve_pmtiles_bin() -> str:
    configured = settings.PMTILES_BIN
    if Path(configured).is_file():
        return configured
    found = shutil.which(configured)
    if found:
        return found
    raise TilesUnavailableError(
        "L'outil 'pmtiles' n'est pas installé sur le serveur. Impossible d'extraire les tuiles hors-ligne."
    )


async def _resolve_source_url() -> str:
    global _cached_source_url
    if settings.PMTILES_SOURCE_URL:
        return settings.PMTILES_SOURCE_URL

    now = time.monotonic()
    if _cached_source_url and (now - _cached_source_url[0]) < _BUILD_CACHE_TTL_SEC:
        return _cached_source_url[1]

    try:
        async with httpx.AsyncClient(timeout=15.0, headers={"User-Agent": settings.USER_AGENT}) as client:
            resp = await client.get("https://build-metadata.protomaps.dev/builds.json")
            resp.raise_for_status()
            builds = resp.json()
            if not isinstance(builds, list) or not builds:
                raise TilesUnavailableError("Impossible de déterminer la source Protomaps la plus récente.")
            latest_key = builds[-1].get("key")
            if not latest_key:
                raise TilesUnavailableError("Réponse Protomaps invalide (clé manquante).")
            url = f"https://build.protomaps.com/{latest_key}"
            _cached_source_url = (now, url)
            return url
    except TilesUnavailableError:
        raise
    except Exception as exc:
        raise TilesUnavailableError(
            f"Impossible d'accéder aux tuiles vectorielles Protomaps : {exc}"
        ) from exc


async def get_or_create_tiles(trip: Any) -> Path:
    bbox = trip.bbox_json
    if not bbox or len(bbox) != 4:
        bbox = [
            min(float(trip.start_lng), float(trip.end_lng)),
            min(float(trip.start_lat), float(trip.end_lat)),
            max(float(trip.start_lng), float(trip.end_lng)),
            max(float(trip.start_lat), float(trip.end_lat)),
        ]
    padded = pad_bbox_km([float(x) for x in bbox], km=2.0)

    updated_dt = ensure_utc(trip.updated_at)
    ts = int(updated_dt.timestamp()) if updated_dt else 0

    tiles_dir = Path(settings.STORAGE_DIR) / "tiles"
    tiles_dir.mkdir(parents=True, exist_ok=True)
    out_path = tiles_dir / f"trip_{trip.id}_{ts}.pmtiles"

    if out_path.is_file() and out_path.stat().st_size > 0:
        return out_path

    pmtiles_bin = _resolve_pmtiles_bin()
    source_url = await _resolve_source_url()
    bbox_arg = f"--bbox={padded[0]:.6f},{padded[1]:.6f},{padded[2]:.6f},{padded[3]:.6f}"

    cmd = [pmtiles_bin, "extract", source_url, str(out_path), bbox_arg, "--maxzoom=13"]
    logger.info("Extracting offline tiles: %s", " ".join(cmd))

    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        _, stderr = await asyncio.wait_for(proc.communicate(), timeout=180.0)
    except asyncio.TimeoutError as exc:
        out_path.unlink(missing_ok=True)
        raise TilesUnavailableError("L'extraction des tuiles hors-ligne a expiré.") from exc
    except Exception as exc:
        out_path.unlink(missing_ok=True)
        raise TilesUnavailableError(f"Échec du lancement de pmtiles : {exc}") from exc

    if proc.returncode != 0 or not out_path.is_file() or out_path.stat().st_size == 0:
        out_path.unlink(missing_ok=True)
        err_msg = stderr.decode("utf-8", errors="ignore").strip()
        raise TilesUnavailableError(
            f"Échec de l'extraction des tuiles PMTiles : {err_msg or 'erreur inconnue'}"
        )

    return out_path
