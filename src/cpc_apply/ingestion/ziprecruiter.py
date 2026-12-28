from __future__ import annotations

import httpx

from cpc_apply.ingestion.base import detect_remote, normalize_url, strip_html
from cpc_apply.models import RawJob


async def fetch_ziprecruiter(
    client: httpx.AsyncClient,
    *,
    api_key: str,
    query: str,
    location: str = "Remote",
    jobs_per_page: int = 25,
) -> list[RawJob]:
    """ZipRecruiter Jobs API connector (requires publisher ZIPRECRUITER_API_KEY).

    Note: Without a ZipRecruiter publisher key, ZipRecruiter listings are also
    aggregated automatically when RAPIDAPI_JSEARCH_KEY or SERPAPI_API_KEY is set.
    """
    if not api_key:
        return []
    url = "https://api.ziprecruiter.com/jobs/v1"
    params = {
        "search": query,
        "location": location if location.lower() != "remote" else "US",
        "jobs_per_page": jobs_per_page,
        "api_key": api_key,
    }
    try:
        resp = await client.get(url, params=params, timeout=20.0)
        if resp.status_code != 200:
            return []
        payload = resp.json()
    except Exception:
        return []

    jobs: list[RawJob] = []
    for item in payload.get("jobs", []):
        title = (item.get("name") or "").strip()
        company = (item.get("hiring_company") or {}).get("name") or "Unknown"
        loc = (item.get("location") or location).strip()
        desc = strip_html(item.get("snippet") or "")
        link = item.get("url") or ""
        if not title or not link:
            continue
        smin = item.get("salary_min")
        smax = item.get("salary_max")
        salary_text = None
        if smin and smax:
            salary_text = f"${smin:,.0f} – ${smax:,.0f}"
        elif item.get("salary_interval"):
            salary_text = str(item.get("salary_interval"))
        jobs.append(
            RawJob(
                source="ziprecruiter",
                external_id=str(item.get("id", "")),
                title=title,
                company=company.strip(),
                location=loc,
                is_remote=detect_remote(title, loc, desc) or location.lower() == "remote",
                url=normalize_url(link),
                description=desc,
                salary_min=float(smin) if smin else None,
                salary_max=float(smax) if smax else None,
                salary_text=salary_text,
                posted_at=item.get("posted_time"),
            )
        )
    return jobs
