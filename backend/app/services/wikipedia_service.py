from __future__ import annotations

import asyncio
import logging
from typing import Any
from urllib.parse import quote

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)


async def _fetch_wikipedia_summary(client: httpx.AsyncClient, wiki_tag: str) -> dict[str, str | None]:
    if ":" in wiki_tag:
        lang, title = wiki_tag.split(":", 1)
        lang = lang.strip().lower() or "fr"
    else:
        lang, title = "fr", wiki_tag
    title = title.strip().replace(" ", "_")
    if not title:
        return {}

    encoded_title = quote(title, safe="")
    url = f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/{encoded_title}"
    resp = await client.get(url)
    if resp.status_code != 200:
        return {}
    data = resp.json()
    thumb = data.get("thumbnail") or {}
    orig = data.get("originalimage") or {}
    content_urls = data.get("content_urls") or {}
    desktop = content_urls.get("desktop") or {}

    return {
        "short_description": (data.get("extract") or "")[:1000] or None,
        "wikipedia_url": desktop.get("page") or f"https://{lang}.wikipedia.org/wiki/{encoded_title}",
        "image_url": thumb.get("source") or orig.get("source") or None,
    }


async def _fetch_wikidata_info(client: httpx.AsyncClient, wikidata_id: str) -> dict[str, str | None]:
    qid = wikidata_id.strip().upper()
    if not qid.startswith("Q"):
        return {}
    resp = await client.get(
        "https://www.wikidata.org/w/api.php",
        params={
            "action": "wbgetentities",
            "ids": qid,
            "props": "sitelinks|claims|descriptions",
            "languages": "fr|en",
            "format": "json",
        },
    )
    if resp.status_code != 200:
        return {}
    entity = (resp.json().get("entities") or {}).get(qid) or {}

    result: dict[str, str | None] = {}
    sitelinks = entity.get("sitelinks") or {}
    frwiki = sitelinks.get("frwiki") or {}
    if frwiki.get("title"):
        wiki_res = await _fetch_wikipedia_summary(client, f"fr:{frwiki['title']}")
        result.update(wiki_res)

    if not result.get("image_url"):
        p18_claims = (entity.get("claims") or {}).get("P18") or []
        if p18_claims:
            mainsnak = p18_claims[0].get("mainsnak") or {}
            datavalue = mainsnak.get("datavalue") or {}
            filename = datavalue.get("value")
            if isinstance(filename, str) and filename.strip():
                safe_name = quote(filename.replace(" ", "_"), safe="")
                result["image_url"] = f"https://commons.wikimedia.org/wiki/Special:FilePath/{safe_name}?width=640"

    if not result.get("short_description"):
        descs = entity.get("descriptions") or {}
        fr_desc = (descs.get("fr") or {}).get("value")
        if fr_desc:
            result["short_description"] = fr_desc

    return result


async def enrich_poi_tags(
    osm_tags: dict[str, Any] | None,
    client: httpx.AsyncClient,
) -> dict[str, str | None]:
    if not osm_tags:
        return {}
    try:
        wiki_tag = osm_tags.get("wikipedia")
        if isinstance(wiki_tag, str) and wiki_tag.strip():
            data = await _fetch_wikipedia_summary(client, wiki_tag)
            if data:
                return data
        wikidata_tag = osm_tags.get("wikidata")
        if isinstance(wikidata_tag, str) and wikidata_tag.strip():
            data = await _fetch_wikidata_info(client, wikidata_tag)
            if data:
                return data
    except Exception as exc:
        logger.debug("Wikipedia/Wikidata enrichment failed: %s", exc)
    return {}


async def enrich_pois_parallel(pois: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Enrich selected POI dicts in parallel (max concurrency 4)."""
    if not pois:
        return pois
    sem = asyncio.Semaphore(4)
    headers = {"User-Agent": settings.USER_AGENT}

    async with httpx.AsyncClient(timeout=12.0, headers=headers, follow_redirects=True) as client:
        async def _enrich_one(poi: dict[str, Any]) -> dict[str, Any]:
            if poi.get("image_url") and poi.get("wikipedia_url"):
                return poi
            async with sem:
                info = await enrich_poi_tags(poi.get("osm_tags"), client)
            if info.get("short_description") and not poi.get("short_description"):
                poi["short_description"] = info["short_description"]
            if info.get("wikipedia_url") and not poi.get("wikipedia_url"):
                poi["wikipedia_url"] = info["wikipedia_url"]
            if info.get("image_url") and not poi.get("image_url"):
                poi["image_url"] = info["image_url"]
            return poi

        await asyncio.gather(*[_enrich_one(p) for p in pois])
    return pois
