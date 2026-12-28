from __future__ import annotations

import httpx

from cpc_apply.ingestion.base import detect_remote, normalize_url
from cpc_apply.models import RawJob


async def fetch_serpapi_google_jobs(
    client: httpx.AsyncClient,
    *,
    api_key: str,
    query: str,
    location: str = "United States",
) -> list[RawJob]:
    """SerpApi Google Jobs connector (aggregates LinkedIn, Indeed, Glassdoor, ZipRecruiter)."""
    if not api_key:
        return []
    params = {
        "engine": "google_jobs",
        "q": query,
        "location": location if location.lower() != "remote" else "United States",
        "api_key": api_key,
        "hl": "en",
    }
    try:
        resp = await client.get("https://serpapi.com/search.json", params=params, timeout=20.0)
        if resp.status_code != 200:
            return []
        payload = resp.json()
    except Exception:
        return []

    jobs: list[RawJob] = []
    for item in payload.get("jobs_results", []):
        title = (item.get("title") or "").strip()
        company = (item.get("company_name") or "Unknown").strip()
        loc = (item.get("location") or location).strip()
        desc = (item.get("description") or "").strip()
        ext = item.get("detected_extensions") or {}
        apply_opts = item.get("apply_options") or []
        apply_url = (apply_opts[0].get("link") if apply_opts else "") or item.get("share_link") or ""
        via = (item.get("via") or "google_jobs").replace("via ", "").strip().lower()
        jobs.append(
            RawJob(
                source=f"serpapi:{via}",
                external_id=str(item.get("job_id", "")),
                title=title,
                company=company,
                location=loc,
                is_remote=bool(ext.get("work_from_home")) or detect_remote(title, loc, desc),
                url=normalize_url(apply_url),
                description=desc,
                salary_text=ext.get("salary"),
                employment_type=ext.get("schedule_type"),
                posted_at=ext.get("posted_at"),
            )
        )
    return jobs
