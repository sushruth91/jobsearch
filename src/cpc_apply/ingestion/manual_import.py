from __future__ import annotations

import csv
from pathlib import Path

from cpc_apply.ingestion.base import build_fingerprint, detect_remote, normalize_url
from cpc_apply.db import Database
from cpc_apply.models import RawJob


def import_manual_job(
    db: Database,
    *,
    title: str,
    company: str,
    url: str,
    location: str = "Remote",
    description: str = "",
    salary_text: str | None = None,
    source: str = "manual",
) -> tuple[int, bool]:
    is_remote = detect_remote(title, location, description)
    canon = normalize_url(url)
    fp = build_fingerprint(company, title, location, is_remote)
    return db.upsert_job(
        fingerprint=fp,
        title=title.strip(),
        company=company.strip(),
        location=location.strip(),
        is_remote=is_remote,
        canonical_url=canon,
        source=source,
        description=description.strip(),
        salary_text=salary_text,
    )


def import_csv_file(db: Database, csv_path: str | Path) -> tuple[int, int]:
    """Import jobs from a CSV with columns: title,company,location,url,description,salary_text."""
    path = Path(csv_path)
    new_count = 0
    merged_count = 0
    with path.open("r", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            title = (row.get("title") or "").strip()
            company = (row.get("company") or "").strip()
            url = (row.get("url") or "").strip()
            if not title or not company or not url:
                continue
            _, is_new = import_manual_job(
                db,
                title=title,
                company=company,
                url=url,
                location=row.get("location") or "Remote",
                description=row.get("description") or "",
                salary_text=row.get("salary_text") or None,
                source="csv_import",
            )
            if is_new:
                new_count += 1
            else:
                merged_count += 1
    return new_count, merged_count


def raw_to_db(db: Database, job: RawJob) -> tuple[int, bool]:
    canon = normalize_url(job.url)
    fp = build_fingerprint(job.company, job.title, job.location, job.is_remote)
    return db.upsert_job(
        fingerprint=fp,
        title=job.title,
        company=job.company,
        location=job.location,
        is_remote=job.is_remote,
        canonical_url=canon,
        source=job.source,
        description=job.description,
        salary_min=job.salary_min,
        salary_max=job.salary_max,
        salary_text=job.salary_text,
        employment_type=job.employment_type,
        posted_at=job.posted_at,
    )
