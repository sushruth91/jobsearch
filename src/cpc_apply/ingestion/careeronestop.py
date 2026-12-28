from __future__ import annotations

import httpx

from cpc_apply.ingestion.base import detect_remote, normalize_url
from cpc_apply.models import RawJob


async def fetch_careeronestop(
    client: httpx.AsyncClient,
    *,
    user_id: str,
    api_token: str,
    keyword: str,
    location: str = "Dallas, TX",
) -> list[RawJob]:
    """U.S. Dept. of Labor CareerOneStop Job API (free key at https://www.careeronestop.org/Developers/WebAPI/web-api.aspx)."""
    if not user_id or not api_token:
        return []
    loc_param = "US" if location.lower() == "remote" else location
    url = f"https://api.careeronestop.org/v1/jobsearch/{user_id}/{keyword}/{loc_param}/50/0/0/0/25/0"
    headers = {"Authorization": f"Bearer {api_token}"}
    try:
        resp = await client.get(url, headers=headers, timeout=20.0)
        if resp.status_code != 200:
            return []
        payload = resp.json()
    except Exception:
        return []

    jobs: list[RawJob] = []
    for item in payload.get("Jobs", []):
        title = (item.get("JobTitle") or "").strip()
        company = (item.get("Company") or "Unknown").strip()
        loc = (item.get("Location") or location).strip()
        link = item.get("URL") or ""
        if not title or not link:
            continue
        jobs.append(
            RawJob(
                source="careeronestop",
                external_id=str(item.get("JvId", "")),
                title=title,
                company=company,
                location=loc,
                is_remote=detect_remote(title, loc, "") or location.lower() == "remote",
                url=normalize_url(link),
                description=(item.get("JobTitle") or "") + " at " + company,
                posted_at=item.get("AccquisitionDate"),
            )
        )
    return jobs
