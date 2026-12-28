from __future__ import annotations

import httpx

from cpc_apply.ingestion.base import detect_remote, normalize_url
from cpc_apply.models import RawJob


async def fetch_usajobs(
    client: httpx.AsyncClient,
    *,
    api_key: str,
    user_agent: str,
    keyword: str,
    location: str = "",
    results_per_page: int = 25,
) -> list[RawJob]:
    if not api_key:
        return []
    url = "https://data.usajobs.gov/api/Search"
    headers = {
        "Host": "data.usajobs.gov",
        "User-Agent": user_agent or "n.chandrika94@gmail.com",
        "Authorization-Key": api_key,
    }
    params: dict[str, str | int] = {
        "Keyword": keyword,
        "ResultsPerPage": results_per_page,
    }
    if location and location.lower() != "remote":
        params["LocationName"] = location
    else:
        params["RemoteIndicator"] = "True"
    try:
        resp = await client.get(url, headers=headers, params=params, timeout=20.0)
        if resp.status_code != 200:
            return []
        payload = resp.json()
    except Exception:
        return []

    jobs: list[RawJob] = []
    items = (payload.get("SearchResult") or {}).get("SearchResultItems") or []
    for entry in items:
        desc_obj = entry.get("MatchedObjectDescriptor") or {}
        title = (desc_obj.get("PositionTitle") or "").strip()
        company = desc_obj.get("OrganizationName") or "U.S. Federal Government"
        loc = desc_obj.get("PositionLocationDisplay") or "Remote"
        qual = desc_obj.get("QualificationSummary") or ""
        user_area = (desc_obj.get("UserArea") or {}).get("Details") or {}
        summary = user_area.get("JobSummary") or qual
        remun = (desc_obj.get("PositionRemuneration") or [{}])[0]
        smin = remun.get("MinimumRange")
        smax = remun.get("MaximumRange")
        rate = remun.get("RateIntervalCode") or ""
        salary_text = f"${smin} – ${smax} ({rate})" if smin and smax else None
        jobs.append(
            RawJob(
                source="usajobs",
                external_id=str(desc_obj.get("PositionID", "")),
                title=title,
                company=company,
                location=loc,
                is_remote=bool(user_area.get("TeleworkEligible"))
                or detect_remote(title, loc, summary),
                url=normalize_url(desc_obj.get("PositionURI") or ""),
                description=f"{summary}\n\n{qual}".strip(),
                salary_min=float(smin) if smin else None,
                salary_max=float(smax) if smax else None,
                salary_text=salary_text,
                posted_at=desc_obj.get("PublicationStartDate"),
            )
        )
    return jobs
