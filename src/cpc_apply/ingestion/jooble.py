from __future__ import annotations

import httpx

from cpc_apply.ingestion.base import detect_remote, normalize_url, strip_html
from cpc_apply.models import RawJob


async def fetch_jooble(
    client: httpx.AsyncClient,
    *,
    api_key: str,
    keywords: str,
    location: str = "Remote",
) -> list[RawJob]:
    """Jooble API connector (free key from https://jooble.org/api/about)."""
    if not api_key:
        return []
    url = f"https://jooble.org/api/{api_key}"
    body = {"keywords": keywords, "location": location}
    try:
        resp = await client.post(url, json=body, timeout=20.0)
        if resp.status_code != 200:
            return []
        payload = resp.json()
    except Exception:
        return []

    jobs: list[RawJob] = []
    for item in payload.get("jobs", []):
        title = (item.get("title") or "").strip()
        company = (item.get("company") or "Unknown").strip()
        loc = (item.get("location") or location).strip()
        desc = strip_html(item.get("snippet") or "")
        jobs.append(
            RawJob(
                source="jooble",
                external_id=str(item.get("id", "")),
                title=title,
                company=company,
                location=loc,
                is_remote=detect_remote(title, loc, desc) or location.lower() == "remote",
                url=normalize_url(item.get("link") or ""),
                description=desc,
                salary_text=(item.get("salary") or "").strip() or None,
                employment_type=item.get("type"),
                posted_at=item.get("updated"),
            )
        )
    return jobs
