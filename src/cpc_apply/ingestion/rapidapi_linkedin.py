from __future__ import annotations

import httpx

from cpc_apply.ingestion.base import detect_remote, normalize_url
from cpc_apply.models import RawJob


async def fetch_rapidapi_linkedin(
    client: httpx.AsyncClient,
    *,
    api_key: str,
    api_host: str,
    query: str,
    location: str = "United States",
) -> list[RawJob]:
    """Optional RapidAPI LinkedIn Job Search connector."""
    if not api_key or not api_host:
        return []
    url = f"https://{api_host}/search-jobs"
    headers = {
        "X-RapidAPI-Key": api_key,
        "X-RapidAPI-Host": api_host,
    }
    params = {"keywords": query, "locationId": "103644278"}
    if location.lower() != "remote":
        params["location"] = location
    try:
        resp = await client.get(url, headers=headers, params=params, timeout=20.0)
        if resp.status_code != 200:
            return []
        payload = resp.json()
    except Exception:
        return []

    items = payload.get("data") or payload.get("jobs") or []
    jobs: list[RawJob] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        title = (item.get("title") or item.get("job_title") or "").strip()
        company_obj = item.get("company")
        company = (
            company_obj.get("name")
            if isinstance(company_obj, dict)
            else (company_obj or item.get("company_name") or "Unknown")
        )
        loc = (item.get("location") or location).strip()
        desc = (item.get("description") or "").strip()
        link = item.get("url") or item.get("job_url") or ""
        if not title or not link:
            continue
        jobs.append(
            RawJob(
                source="linkedin_rapidapi",
                external_id=str(item.get("id", "")),
                title=title,
                company=str(company).strip(),
                location=loc,
                is_remote=detect_remote(title, loc, desc) or location.lower() == "remote",
                url=normalize_url(link),
                description=desc,
                posted_at=item.get("postDate") or item.get("posted_at"),
            )
        )
    return jobs
