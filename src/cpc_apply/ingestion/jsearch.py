from __future__ import annotations

import httpx

from cpc_apply.ingestion.base import detect_remote, normalize_url
from cpc_apply.models import RawJob


async def fetch_jsearch(
    client: httpx.AsyncClient,
    *,
    rapidapi_key: str,
    query: str,
    num_pages: int = 1,
) -> list[RawJob]:
    """Optional RapidAPI JSearch connector (aggregates Google Jobs → LinkedIn, Indeed, ZipRecruiter, Glassdoor)."""
    if not rapidapi_key:
        return []
    url = "https://jsearch.p.rapidapi.com/search"
    headers = {
        "X-RapidAPI-Key": rapidapi_key,
        "X-RapidAPI-Host": "jsearch.p.rapidapi.com",
    }
    params = {
        "query": query,
        "page": "1",
        "num_pages": str(num_pages),
        "date_posted": "week",
    }
    try:
        resp = await client.get(url, headers=headers, params=params, timeout=20.0)
        if resp.status_code != 200:
            return []
        payload = resp.json()
    except Exception:
        return []

    jobs: list[RawJob] = []
    for item in payload.get("data", []):
        title = (item.get("job_title") or "").strip()
        company = (item.get("employer_name") or "Unknown").strip()
        city = item.get("job_city") or ""
        state = item.get("job_state") or ""
        is_remote = bool(item.get("job_is_remote"))
        loc = "Remote" if is_remote else (", ".join(p for p in (city, state) if p) or "United States")
        desc = (item.get("job_description") or "").strip()
        smin = item.get("job_min_salary")
        smax = item.get("job_max_salary")
        period = item.get("job_salary_period") or ""
        salary_text = None
        if smin and smax:
            salary_text = f"${smin:,.0f} – ${smax:,.0f} {period}".strip()
        publisher = (item.get("job_publisher") or "jsearch").lower()
        jobs.append(
            RawJob(
                source=f"jsearch:{publisher}",
                external_id=str(item.get("job_id", "")),
                title=title,
                company=company,
                location=loc,
                is_remote=is_remote or detect_remote(title, loc, desc),
                url=normalize_url(item.get("job_apply_link") or item.get("job_google_link") or ""),
                description=desc,
                salary_min=float(smin) if smin else None,
                salary_max=float(smax) if smax else None,
                salary_text=salary_text,
                employment_type=item.get("job_employment_type"),
                posted_at=item.get("job_posted_at_datetime_utc"),
            )
        )
    return jobs
