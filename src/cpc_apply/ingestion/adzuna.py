from __future__ import annotations

import httpx

from cpc_apply.ingestion.base import detect_remote, normalize_url, strip_html
from cpc_apply.models import RawJob


async def fetch_adzuna(
    client: httpx.AsyncClient,
    *,
    app_id: str,
    app_key: str,
    query: str,
    location: str = "",
    results_per_page: int = 25,
) -> list[RawJob]:
    if not app_id or not app_key:
        return []
    url = "https://api.adzuna.com/v1/api/jobs/us/search/1"
    params = {
        "app_id": app_id,
        "app_key": app_key,
        "what": query,
        "results_per_page": results_per_page,
        "content-type": "application/json",
    }
    if location and location.lower() != "remote":
        params["where"] = location
    try:
        resp = await client.get(url, params=params, timeout=20.0)
        if resp.status_code != 200:
            return []
        payload = resp.json()
    except Exception:
        return []

    jobs: list[RawJob] = []
    for item in payload.get("results", []):
        title = (item.get("title") or "").strip()
        company = (item.get("company") or {}).get("display_name") or "Unknown"
        loc = (item.get("location") or {}).get("display_name") or location or "United States"
        desc = strip_html(item.get("description") or "")
        smin = item.get("salary_min")
        smax = item.get("salary_max")
        salary_text = None
        if smin and smax:
            salary_text = f"${smin:,.0f} – ${smax:,.0f}"
        elif smin:
            salary_text = f"From ${smin:,.0f}"
        jobs.append(
            RawJob(
                source="adzuna",
                external_id=str(item.get("id", "")),
                title=title,
                company=company,
                location=loc,
                is_remote=detect_remote(title, loc, desc) or location.lower() == "remote",
                url=normalize_url(item.get("redirect_url") or ""),
                description=desc,
                salary_min=float(smin) if smin else None,
                salary_max=float(smax) if smax else None,
                salary_text=salary_text,
                employment_type=item.get("contract_time"),
                posted_at=item.get("created"),
            )
        )
    return jobs
