from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from cpc_apply.models import ApplicationStatus, ScoreBreakdown, TailoredPacket

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fingerprint TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    company TEXT NOT NULL,
    location TEXT NOT NULL,
    is_remote INTEGER NOT NULL DEFAULT 0,
    canonical_url TEXT NOT NULL,
    all_urls_json TEXT NOT NULL DEFAULT '[]',
    sources_json TEXT NOT NULL DEFAULT '[]',
    description TEXT NOT NULL DEFAULT '',
    salary_min REAL,
    salary_max REAL,
    salary_text TEXT,
    employment_type TEXT,
    posted_at TEXT,
    discovered_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS job_scores (
    job_id INTEGER PRIMARY KEY,
    total_score INTEGER NOT NULL,
    recommended_track TEXT NOT NULL,
    track_label TEXT NOT NULL,
    excluded INTEGER NOT NULL DEFAULT 0,
    is_non_phone_signal INTEGER NOT NULL DEFAULT 0,
    is_fixed_pay_signal INTEGER NOT NULL DEFAULT 0,
    breakdown_json TEXT NOT NULL,
    scored_at TEXT NOT NULL,
    FOREIGN KEY (job_id) REFERENCES jobs(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS tailored_packets (
    job_id INTEGER PRIMARY KEY,
    track TEXT NOT NULL,
    resume_docx_path TEXT NOT NULL,
    cover_letter_docx_path TEXT NOT NULL,
    cover_letter_text TEXT NOT NULL,
    qa_answers_json TEXT NOT NULL,
    used_gemini INTEGER NOT NULL DEFAULT 0,
    generated_at TEXT NOT NULL,
    FOREIGN KEY (job_id) REFERENCES jobs(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS applications (
    job_id INTEGER PRIMARY KEY,
    status TEXT NOT NULL DEFAULT 'discovered',
    notes TEXT NOT NULL DEFAULT '',
    applied_at TEXT,
    follow_up_date TEXT,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (job_id) REFERENCES jobs(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_scores_total ON job_scores(total_score DESC);
CREATE INDEX IF NOT EXISTS idx_apps_status ON applications(status);
"""


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class Database:
    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.init_schema()

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(SCHEMA_SQL)

    def upsert_job(
        self,
        *,
        fingerprint: str,
        title: str,
        company: str,
        location: str,
        is_remote: bool,
        canonical_url: str,
        source: str,
        description: str,
        salary_min: float | None = None,
        salary_max: float | None = None,
        salary_text: str | None = None,
        employment_type: str | None = None,
        posted_at: str | None = None,
    ) -> tuple[int, bool]:
        """Insert or merge a normalized job. Returns (job_id, is_new)."""
        now = _now_iso()
        with self.connect() as conn:
            row = conn.execute(
                "SELECT id, all_urls_json, sources_json, description, salary_min, salary_max, salary_text "
                "FROM jobs WHERE fingerprint = ?",
                (fingerprint,),
            ).fetchone()
            if row is None:
                cur = conn.execute(
                    """
                    INSERT INTO jobs (
                        fingerprint, title, company, location, is_remote, canonical_url,
                        all_urls_json, sources_json, description, salary_min, salary_max,
                        salary_text, employment_type, posted_at, discovered_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        fingerprint,
                        title,
                        company,
                        location,
                        int(is_remote),
                        canonical_url,
                        json.dumps([canonical_url]),
                        json.dumps([source]),
                        description,
                        salary_min,
                        salary_max,
                        salary_text,
                        employment_type,
                        posted_at,
                        now,
                        now,
                    ),
                )
                job_id = int(cur.lastrowid)
                conn.execute(
                    "INSERT OR IGNORE INTO applications (job_id, status, updated_at) VALUES (?, ?, ?)",
                    (job_id, ApplicationStatus.DISCOVERED.value, now),
                )
                return job_id, True

            job_id = int(row["id"])
            urls: list[str] = json.loads(row["all_urls_json"])
            if canonical_url and canonical_url not in urls:
                urls.append(canonical_url)
            sources: list[str] = json.loads(row["sources_json"])
            if source and source not in sources:
                sources.append(source)
            best_desc = description if len(description) > len(row["description"] or "") else row["description"]
            conn.execute(
                """
                UPDATE jobs SET
                    all_urls_json = ?,
                    sources_json = ?,
                    description = ?,
                    salary_min = COALESCE(salary_min, ?),
                    salary_max = COALESCE(salary_max, ?),
                    salary_text = COALESCE(salary_text, ?),
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    json.dumps(urls),
                    json.dumps(sources),
                    best_desc,
                    salary_min,
                    salary_max,
                    salary_text,
                    now,
                    job_id,
                ),
            )
            return job_id, False

    def save_score(self, job_id: int, score: ScoreBreakdown) -> None:
        now = _now_iso()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO job_scores (
                    job_id, total_score, recommended_track, track_label, excluded,
                    is_non_phone_signal, is_fixed_pay_signal, breakdown_json, scored_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(job_id) DO UPDATE SET
                    total_score = excluded.total_score,
                    recommended_track = excluded.recommended_track,
                    track_label = excluded.track_label,
                    excluded = excluded.excluded,
                    is_non_phone_signal = excluded.is_non_phone_signal,
                    is_fixed_pay_signal = excluded.is_fixed_pay_signal,
                    breakdown_json = excluded.breakdown_json,
                    scored_at = excluded.scored_at
                """,
                (
                    job_id,
                    score.total,
                    score.recommended_track.value,
                    score.track_label,
                    int(score.excluded),
                    int(score.is_non_phone_signal),
                    int(score.is_fixed_pay_signal),
                    score.model_dump_json(),
                    now,
                ),
            )

    def save_packet(self, packet: TailoredPacket) -> None:
        now = _now_iso()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO tailored_packets (
                    job_id, track, resume_docx_path, cover_letter_docx_path,
                    cover_letter_text, qa_answers_json, used_gemini, generated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(job_id) DO UPDATE SET
                    track = excluded.track,
                    resume_docx_path = excluded.resume_docx_path,
                    cover_letter_docx_path = excluded.cover_letter_docx_path,
                    cover_letter_text = excluded.cover_letter_text,
                    qa_answers_json = excluded.qa_answers_json,
                    used_gemini = excluded.used_gemini,
                    generated_at = excluded.generated_at
                """,
                (
                    packet.job_id,
                    packet.track.value,
                    packet.resume_docx_path,
                    packet.cover_letter_docx_path,
                    packet.cover_letter_text,
                    json.dumps(packet.qa_answers),
                    int(packet.used_gemini),
                    now,
                ),
            )
            row = conn.execute(
                "SELECT status FROM applications WHERE job_id = ?", (packet.job_id,)
            ).fetchone()
            if row and row["status"] in ("discovered", "shortlisted"):
                conn.execute(
                    "UPDATE applications SET status = ?, updated_at = ? WHERE job_id = ?",
                    (ApplicationStatus.TAILORED.value, now, packet.job_id),
                )

    def update_application(
        self,
        job_id: int,
        status: ApplicationStatus | str,
        notes: str | None = None,
        follow_up_date: str | None = None,
    ) -> None:
        now = _now_iso()
        status_val = status.value if isinstance(status, ApplicationStatus) else status
        applied_at = now if status_val == ApplicationStatus.APPLIED.value else None
        with self.connect() as conn:
            existing = conn.execute(
                "SELECT notes, applied_at, follow_up_date FROM applications WHERE job_id = ?",
                (job_id,),
            ).fetchone()
            final_notes = notes if notes is not None else (existing["notes"] if existing else "")
            final_applied = (
                existing["applied_at"] if (existing and existing["applied_at"]) else applied_at
            )
            final_followup = (
                follow_up_date
                if follow_up_date is not None
                else (existing["follow_up_date"] if existing else None)
            )
            conn.execute(
                """
                INSERT INTO applications (job_id, status, notes, applied_at, follow_up_date, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(job_id) DO UPDATE SET
                    status = excluded.status,
                    notes = excluded.notes,
                    applied_at = COALESCE(applications.applied_at, excluded.applied_at),
                    follow_up_date = excluded.follow_up_date,
                    updated_at = excluded.updated_at
                """,
                (job_id, status_val, final_notes, final_applied, final_followup, now),
            )

    def list_jobs(
        self,
        *,
        min_score: int = 0,
        track: str | None = None,
        status: str | None = None,
        remote_only: bool = False,
        non_phone_only: bool = False,
        include_excluded: bool = False,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        clauses = ["1=1"]
        params: list[Any] = []
        if not include_excluded:
            clauses.append("COALESCE(s.excluded, 0) = 0")
        if min_score > 0:
            clauses.append("COALESCE(s.total_score, 0) >= ?")
            params.append(min_score)
        if track:
            clauses.append("s.recommended_track = ?")
            params.append(track)
        if status:
            clauses.append("COALESCE(a.status, 'discovered') = ?")
            params.append(status)
        if remote_only:
            clauses.append("j.is_remote = 1")
        if non_phone_only:
            clauses.append("COALESCE(s.is_non_phone_signal, 0) = 1")

        sql = f"""
            SELECT
                j.*,
                s.total_score,
                s.recommended_track,
                s.track_label,
                s.excluded,
                s.is_non_phone_signal,
                s.is_fixed_pay_signal,
                s.breakdown_json,
                a.status,
                a.notes,
                a.applied_at,
                a.follow_up_date,
                CASE WHEN p.job_id IS NOT NULL THEN 1 ELSE 0 END AS has_packet
            FROM jobs j
            LEFT JOIN job_scores s ON s.job_id = j.id
            LEFT JOIN applications a ON a.job_id = j.id
            LEFT JOIN tailored_packets p ON p.job_id = j.id
            WHERE {' AND '.join(clauses)}
            ORDER BY COALESCE(s.total_score, -1) DESC, j.discovered_at DESC
            LIMIT ?
        """
        params.append(limit)
        with self.connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        result: list[dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            item["all_urls"] = json.loads(item.pop("all_urls_json", "[]"))
            item["sources"] = json.loads(item.pop("sources_json", "[]"))
            item["breakdown"] = (
                json.loads(item.pop("breakdown_json")) if item.get("breakdown_json") else None
            )
            result.append(item)
        return result

    def get_job(self, job_id: int) -> dict[str, Any] | None:
        sql = """
            SELECT
                j.*,
                s.total_score,
                s.recommended_track,
                s.track_label,
                s.excluded,
                s.is_non_phone_signal,
                s.is_fixed_pay_signal,
                s.breakdown_json,
                a.status,
                a.notes,
                a.applied_at,
                a.follow_up_date,
                p.resume_docx_path,
                p.cover_letter_docx_path,
                p.cover_letter_text,
                p.qa_answers_json,
                p.used_gemini,
                p.generated_at AS packet_generated_at
            FROM jobs j
            LEFT JOIN job_scores s ON s.job_id = j.id
            LEFT JOIN applications a ON a.job_id = j.id
            LEFT JOIN tailored_packets p ON p.job_id = j.id
            WHERE j.id = ?
        """
        with self.connect() as conn:
            row = conn.execute(sql, (job_id,)).fetchone()
        if not row:
            return None
        item = dict(row)
        item["all_urls"] = json.loads(item.pop("all_urls_json", "[]"))
        item["sources"] = json.loads(item.pop("sources_json", "[]"))
        item["breakdown"] = (
            json.loads(item.pop("breakdown_json")) if item.get("breakdown_json") else None
        )
        item["qa_answers"] = (
            json.loads(item.pop("qa_answers_json")) if item.get("qa_answers_json") else None
        )
        return item

    def get_stats(self) -> dict[str, Any]:
        with self.connect() as conn:
            total_jobs = conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
            excluded_jobs = conn.execute(
                "SELECT COUNT(*) FROM job_scores WHERE excluded = 1"
            ).fetchone()[0]
            high_matches = conn.execute(
                "SELECT COUNT(*) FROM job_scores WHERE excluded = 0 AND total_score >= 65"
            ).fetchone()[0]
            status_rows = conn.execute(
                "SELECT status, COUNT(*) AS cnt FROM applications GROUP BY status"
            ).fetchall()
            track_rows = conn.execute(
                "SELECT recommended_track, COUNT(*) AS cnt FROM job_scores WHERE excluded = 0 GROUP BY recommended_track"
            ).fetchall()
        return {
            "total_jobs": total_jobs,
            "excluded_jobs": excluded_jobs,
            "high_matches": high_matches,
            "by_status": {r["status"]: r["cnt"] for r in status_rows},
            "by_track": {r["recommended_track"]: r["cnt"] for r in track_rows},
        }
