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
    "revenue cycle",
    "rcm",
    "billing",
    "data entry",
    "data analyst",
    "data quality",
    "operations specialist",
    "operations analyst",
    "back office",
    "back-office",
    "document",
    "prior auth",
    "authorization",
    "reporting analyst",
    "sql",
    "power bi",
    "audit",
    "compliance",
    "hl7",
    "edi",
    "records",
)


def _is_potentially_relevant(title: str) -> bool:
    low = (title or "").lower()
    return any(term in low for term in RELEVANCE_TERMS)


async def fetch_greenhouse_board(
    client: httpx.AsyncClient, company_name: str, slug: str
) -> list[RawJob]:
    url = f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true"
    try:
        resp = await client.get(url, timeout=15.0)
        if resp.status_code != 200:
            return []
        payload = resp.json()
    except Exception:
        return []

    jobs: list[RawJob] = []
    for item in payload.get("jobs", []):
        title = item.get("title", "").strip()
        if not _is_potentially_relevant(title):
            continue
        loc = (item.get("location") or {}).get("name") or "Unknown"
        desc = strip_html(item.get("content") or "")
        jobs.append(
            RawJob(
                source=f"greenhouse:{slug}",
                external_id=str(item.get("id", "")),
                title=title,
                company=company_name,
                location=loc,
                is_remote=detect_remote(title, loc, desc),
                url=normalize_url(item.get("absolute_url") or ""),
                description=desc,
                posted_at=item.get("updated_at"),
            )
        )
    return jobs


async def fetch_lever_board(
    client: httpx.AsyncClient, company_name: str, slug: str
) -> list[RawJob]:
    url = f"https://api.lever.co/v0/postings/{slug}?mode=json"
    try:
        resp = await client.get(url, timeout=15.0)
        if resp.status_code != 200:
            return []
        payload = resp.json()
        if not isinstance(payload, list):
            return []
    except Exception:
        return []

    jobs: list[RawJob] = []
    for item in payload:
        title = (item.get("text") or "").strip()
        if not _is_potentially_relevant(title):
            continue
        cats = item.get("categories") or {}
        loc = cats.get("location") or item.get("workplaceType") or "Unknown"
        desc = strip_html(item.get("descriptionPlain") or item.get("description") or "")
        workplace = (item.get("workplaceType") or "").lower()
        is_remote = workplace == "remote" or detect_remote(title, loc, desc)
        jobs.append(
            RawJob(
                source=f"lever:{slug}",
                external_id=str(item.get("id", "")),
                title=title,
                company=company_name,
                location=loc,
                is_remote=is_remote,
                url=normalize_url(item.get("hostedUrl") or ""),
                description=desc,
                employment_type=cats.get("commitment"),
            )
        )
    return jobs


async def fetch_ashby_board(
    client: httpx.AsyncClient, company_name: str, slug: str
) -> list[RawJob]:
    url = f"https://api.ashbyhq.com/posting-api/job-board/{slug}"
    try:
        resp = await client.get(url, timeout=15.0)
        if resp.status_code != 200:
            return []
        payload = resp.json()
    except Exception:
        return []

    jobs: list[RawJob] = []
    for item in payload.get("jobs", []):
        title = (item.get("title") or "").strip()
        if not _is_potentially_relevant(title):
            continue
        loc = item.get("location") or ("Remote" if item.get("isRemote") else "Unknown")
        desc = strip_html(item.get("descriptionPlain") or item.get("descriptionHtml") or "")
        is_remote = bool(item.get("isRemote")) or detect_remote(title, loc, desc)
        jobs.append(
            RawJob(
                source=f"ashby:{slug}",
                external_id=str(item.get("id", "")),
                title=title,
                company=company_name,
                location=loc,
                is_remote=is_remote,
                url=normalize_url(item.get("jobUrl") or ""),
                description=desc,
                employment_type=item.get("employmentType"),
                posted_at=item.get("publishedAt"),
            )
        )
    return jobs
