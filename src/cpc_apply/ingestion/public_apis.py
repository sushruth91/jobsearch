from __future__ import annotations

import httpx

from cpc_apply.ingestion.base import detect_remote, normalize_url, strip_html
from cpc_apply.models import RawJob

RELEVANCE_TERMS = (
    "coder",
    "coding",
    "cpc",
    "icd-10",
    "cpt",
    "claims",
    "billing",
    "revenue cycle",
    "rcm",
    "data entry",
    "data analyst",
    "data quality",
    "operations specialist",
    "operations analyst",
    "back office",
    "back-office",
    "document",
    "prior auth",
    "reporting",
    "sql",
    "power bi",
    "audit",
    "compliance",
    "records",
    "healthcare",
    "health information",
    "administrative",
)


def _relevant(title: str) -> bool:
    low = (title or "").lower()
    return any(t in low for t in RELEVANCE_TERMS)


async def fetch_remotive(client: httpx.AsyncClient, search: str = "") -> list[RawJob]:
    """Zero-key public Remote jobs API (https://remotive.com/api/remote-jobs)."""
    params = {"search": search} if search else {}
    try:
        resp = await client.get("https://remotive.com/api/remote-jobs", params=params, timeout=15.0)
        if resp.status_code != 200:
            return []
        payload = resp.json()
    except Exception:
        return []

    jobs: list[RawJob] = []
    for item in payload.get("jobs", []):
        title = (item.get("title") or "").strip()
        if not search and not _relevant(title):
            continue
        loc = item.get("candidate_required_location") or "Remote"
        desc = strip_html(item.get("description") or "")
        salary = (item.get("salary") or "").strip() or None
        jobs.append(
            RawJob(
                source="remotive",
                external_id=str(item.get("id", "")),
                title=title,
                company=(item.get("company_name") or "Unknown").strip(),
                location=loc,
                is_remote=True,
                url=normalize_url(item.get("url") or ""),
                description=desc,
                salary_text=salary,
                employment_type=item.get("job_type"),
                posted_at=item.get("publication_date"),
            )
        )
    return jobs


async def fetch_arbeitnow(client: httpx.AsyncClient) -> list[RawJob]:
    """Zero-key public job board API (https://www.arbeitnow.com/api/job-board-api)."""
    try:
        resp = await client.get("https://www.arbeitnow.com/api/job-board-api", timeout=15.0)
        if resp.status_code != 200:
            return []
        payload = resp.json()
    except Exception:
        return []

    jobs: list[RawJob] = []
    for item in payload.get("data", []):
        title = (item.get("title") or "").strip()
        if not _relevant(title):
            continue
        loc = item.get("location") or ("Remote" if item.get("remote") else "Unknown")
        desc = strip_html(item.get("description") or "")
        jobs.append(
            RawJob(
                source="arbeitnow",
                external_id=str(item.get("slug", "")),
                title=title,
                company=(item.get("company_name") or "Unknown").strip(),
                location=loc,
                is_remote=bool(item.get("remote")) or detect_remote(title, loc, desc),
                url=normalize_url(item.get("url") or ""),
                description=desc,
                posted_at=str(item.get("created_at", "")),
            )
        )
    return jobs


async def fetch_themuse(client: httpx.AsyncClient, page: int = 1) -> list[RawJob]:
    """Zero-key public jobs API from The Muse (https://www.themuse.com/api/public/jobs)."""
    params = {"page": page, "location": "Flexible / Remote"}
    try:
        resp = await client.get("https://www.themuse.com/api/public/jobs", params=params, timeout=15.0)
        if resp.status_code != 200:
            return []
        payload = resp.json()
    except Exception:
        return []

    jobs: list[RawJob] = []
    for item in payload.get("results", []):
        title = (item.get("name") or "").strip()
        if not _relevant(title):
            continue
        locs = [l.get("name", "") for l in (item.get("locations") or []) if l.get("name")]
        loc = ", ".join(locs) or "Remote"
        desc = strip_html(item.get("contents") or "")
        company = (item.get("company") or {}).get("name") or "Unknown"
        refs = item.get("refs") or {}
        jobs.append(
            RawJob(
                source="themuse",
                external_id=str(item.get("id", "")),
                title=title,
                company=company.strip(),
                location=loc,
                is_remote=detect_remote(title, loc, desc) or "flexible" in loc.lower(),
                url=normalize_url(refs.get("landing_page") or ""),
                description=desc,
                posted_at=item.get("publication_date"),
            )
        )
    return jobs
