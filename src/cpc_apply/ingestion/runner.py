from __future__ import annotations

import asyncio
from typing import Any

import httpx

from cpc_apply.config import Settings, load_sources_config
from cpc_apply.db import Database
from cpc_apply.ingestion.adzuna import fetch_adzuna
from cpc_apply.ingestion.ats_public import (
    fetch_ashby_board,
    fetch_greenhouse_board,
    fetch_lever_board,
)
from cpc_apply.ingestion.careeronestop import fetch_careeronestop
from cpc_apply.ingestion.jooble import fetch_jooble
from cpc_apply.ingestion.jsearch import fetch_jsearch
from cpc_apply.ingestion.manual_import import raw_to_db
from cpc_apply.ingestion.public_apis import (
    fetch_arbeitnow,
    fetch_remotive,
    fetch_themuse,
)
from cpc_apply.ingestion.rapidapi_linkedin import fetch_rapidapi_linkedin
from cpc_apply.ingestion.serpapi import fetch_serpapi_google_jobs
from cpc_apply.ingestion.usajobs import fetch_usajobs
from cpc_apply.ingestion.ziprecruiter import fetch_ziprecruiter
from cpc_apply.models import RawJob


async def run_all_connectors(settings: Settings | None = None) -> dict[str, Any]:
    cfg = settings or Settings()
    sources = load_sources_config(cfg)
    db = Database(cfg.db_path)

    stats: dict[str, Any] = {
        "fetched": 0,
        "new": 0,
        "merged": 0,
        "by_source": {},
        "skipped_connectors": [],
    }

    tasks: list[asyncio.Future[list[RawJob]] | Any] = []
    async with httpx.AsyncClient(
        headers={"User-Agent": "CPC-Job-Apply-Local/0.1 (+personal job search)"},
        follow_redirects=True,
    ) as client:
        # 1. Zero-key Public ATS Company Boards
        for board in sources.get("greenhouse_boards", []):
            tasks.append(fetch_greenhouse_board(client, board["name"], board["slug"]))
        for board in sources.get("lever_boards", []):
            tasks.append(fetch_lever_board(client, board["name"], board["slug"]))
        for board in sources.get("ashby_boards", []):
            tasks.append(fetch_ashby_board(client, board["name"], board["slug"]))

        # 2. Zero-key Public Job APIs (Remotive, Arbeitnow, The Muse)
        tasks.append(fetch_remotive(client))
        tasks.append(fetch_remotive(client, search="medical"))
        tasks.append(fetch_remotive(client, search="data entry"))
        tasks.append(fetch_arbeitnow(client))
        tasks.append(fetch_themuse(client, page=1))
        tasks.append(fetch_themuse(client, page=2))

        queries = sources.get("search_queries", [])

        # 3. Keyed Providers
        if cfg.adzuna_app_id and cfg.adzuna_app_key:
            for q in queries:
                tasks.append(
                    fetch_adzuna(
                        client,
                        app_id=cfg.adzuna_app_id,
                        app_key=cfg.adzuna_app_key,
                        query=q["query"],
                        location=q.get("location", ""),
                    )
                )
        else:
            stats["skipped_connectors"].append("adzuna (missing ADZUNA_APP_ID / ADZUNA_APP_KEY)")

        if cfg.usajobs_api_key:
            for q in queries[:4]:
                tasks.append(
                    fetch_usajobs(
                        client,
                        api_key=cfg.usajobs_api_key,
                        user_agent=cfg.usajobs_user_agent,
                        keyword=q["query"],
                        location=q.get("location", ""),
                    )
                )
        else:
            stats["skipped_connectors"].append("usajobs (missing USAJOBS_API_KEY)")

        if cfg.rapidapi_jsearch_key:
            for q in queries:
                full_q = f"{q['query']} {q.get('location', '')}".strip()
                tasks.append(
                    fetch_jsearch(client, rapidapi_key=cfg.rapidapi_jsearch_key, query=full_q)
                )
        else:
            stats["skipped_connectors"].append("jsearch (missing RAPIDAPI_JSEARCH_KEY)")

        if cfg.serpapi_api_key:
            for q in queries:
                tasks.append(
                    fetch_serpapi_google_jobs(
                        client,
                        api_key=cfg.serpapi_api_key,
                        query=q["query"],
                        location=q.get("location", "United States"),
                    )
                )
        else:
            stats["skipped_connectors"].append("serpapi (missing SERPAPI_API_KEY)")

        if cfg.jooble_api_key:
            for q in queries:
                tasks.append(
                    fetch_jooble(
                        client,
                        api_key=cfg.jooble_api_key,
                        keywords=q["query"],
                        location=q.get("location", "Remote"),
                    )
                )
        else:
            stats["skipped_connectors"].append("jooble (missing JOOBLE_API_KEY)")

        if cfg.rapidapi_linkedin_key:
            for q in queries[:4]:
                tasks.append(
                    fetch_rapidapi_linkedin(
                        client,
                        api_key=cfg.rapidapi_linkedin_key,
                        api_host=cfg.rapidapi_linkedin_host,
                        query=q["query"],
                        location=q.get("location", "United States"),
                    )
                )
        else:
            stats["skipped_connectors"].append("linkedin_rapidapi (missing RAPIDAPI_LINKEDIN_KEY)")

        if cfg.careeronestop_user_id and cfg.careeronestop_api_token:
            for q in queries[:4]:
                tasks.append(
                    fetch_careeronestop(
                        client,
                        user_id=cfg.careeronestop_user_id,
                        api_token=cfg.careeronestop_api_token,
                        keyword=q["query"],
                        location=q.get("location", "Dallas, TX"),
                    )
                )
        else:
            stats["skipped_connectors"].append(
                "careeronestop (missing CAREERONESTOP_USER_ID / CAREERONESTOP_API_TOKEN)"
            )

        if cfg.ziprecruiter_api_key:
            for q in queries:
                tasks.append(
                    fetch_ziprecruiter(
                        client,
                        api_key=cfg.ziprecruiter_api_key,
                        query=q["query"],
                        location=q.get("location", "Remote"),
                    )
                )
        else:
            stats["skipped_connectors"].append("ziprecruiter (missing ZIPRECRUITER_API_KEY)")

        results = await asyncio.gather(*tasks, return_exceptions=True)

    for batch in results:
        if isinstance(batch, Exception) or not isinstance(batch, list):
            continue
        for job in batch:
            if not job.url or not job.title:
                continue
            stats["fetched"] += 1
            stats["by_source"][job.source] = stats["by_source"].get(job.source, 0) + 1
            _, is_new = raw_to_db(db, job)
            if is_new:
                stats["new"] += 1
            else:
                stats["merged"] += 1

    return stats
