from __future__ import annotations

import asyncio
from pathlib import Path

import typer
import uvicorn

from cpc_apply.config import Settings, load_scoring_rules
from cpc_apply.db import Database
from cpc_apply.ingestion.manual_import import import_csv_file
from cpc_apply.ingestion.runner import run_all_connectors
from cpc_apply.scoring.scorer import score_job
from cpc_apply.tailoring.service import generate_packet_for_job
from cpc_apply.web.app import create_app

app = typer.Typer(
    name="cpc-apply",
    help="Job discovery, multi-track scoring, tailoring, and assisted-apply system for Chandrika Nagaraj.",
)


@app.command()
def fetch() -> None:
    """Fetch open positions from public ATS boards and configured API connectors."""
    cfg = Settings()
    stats = asyncio.run(run_all_connectors(cfg))
    typer.echo(
        f"Fetched {stats['fetched']} postings -> {stats['new']} new, {stats['merged']} merged."
    )
    if stats["by_source"]:
        typer.echo("By source: " + ", ".join(f"{k}={v}" for k, v in stats["by_source"].items()))
    if stats["skipped_connectors"]:
        typer.echo("Skipped (no API key): " + "; ".join(stats["skipped_connectors"]))


@app.command()
def score() -> None:
    """Score or re-score all jobs in SQLite against Chandrika's multi-track rules."""
    cfg = Settings()
    db = Database(cfg.db_path)
    rules = load_scoring_rules(cfg)
    jobs = db.list_jobs(include_excluded=True, limit=5000)
    excluded = 0
    for j in jobs:
        bd = score_job(j, rules)
        db.save_score(j["id"], bd)
        if bd.excluded:
            excluded += 1
    typer.echo(f"Scored {len(jobs)} jobs ({len(jobs) - excluded} active, {excluded} excluded).")


@app.command()
def tailor(
    min_score: int = typer.Option(60, help="Generate packets for jobs with score >= min_score."),
    no_gemini: bool = typer.Option(False, help="Force Jinja2 templates only (skip Gemini API)."),
) -> None:
    """Generate tailored ATS-safe DOCX resumes, cover letters, and Q&A packets."""
    cfg = Settings()
    db = Database(cfg.db_path)
    jobs = db.list_jobs(min_score=min_score, include_excluded=False, limit=200)
    count = 0
    for j in jobs:
        packet = generate_packet_for_job(db, j["id"], settings=cfg, use_gemini=not no_gemini)
        tag = "Gemini+Jinja2" if packet.used_gemini else "Jinja2"
        typer.echo(f"[{j['id']}] {j['company']} — {j['title']} ({tag})")
        count += 1
    typer.echo(f"Generated {count} tailored packet(s).")


@app.command("import-csv")
def import_csv(path: Path) -> None:
    """Import jobs from a CSV (columns: title,company,location,url,description,salary_text)."""
    cfg = Settings()
    db = Database(cfg.db_path)
    new_cnt, merged_cnt = import_csv_file(db, path)
    typer.echo(f"CSV import complete: {new_cnt} new, {merged_cnt} merged.")


@app.command()
def digest(min_score: int = typer.Option(50, help="Minimum score for digest.")) -> None:
    """Print a Markdown digest of top-matched positions."""
    cfg = Settings()
    db = Database(cfg.db_path)
    jobs = db.list_jobs(min_score=min_score, include_excluded=False, limit=25)
    typer.echo(f"# Top Matches for Chandrika Nagaraj (Score >= {min_score})\n")
    for j in jobs:
        flags = []
        if j.get("is_remote"):
            flags.append("Remote")
        if j.get("is_non_phone_signal"):
            flags.append("Non-Phone")
        if j.get("is_fixed_pay_signal"):
            flags.append("Fixed Pay")
        typer.echo(
            f"- **[{j['total_score']}] {j['title']}** — {j['company']} ({', '.join(flags) or j['location']}) "
            f"| Track: {j['track_label']} | [Apply]({j['canonical_url']})"
        )


@app.command()
def serve(
    host: str = typer.Option("127.0.0.1", help="Host interface to bind."),
    port: int = typer.Option(8000, help="Port to bind."),
) -> None:
    """Start the local FastAPI web dashboard."""
    cfg = Settings()
    web_app = create_app(cfg)
    typer.echo(f"Starting dashboard at http://{host}:{port}")
    uvicorn.run(web_app, host=host, port=port)


@app.command()
def apply(job_id: int) -> None:
    """Launch optional headed Playwright assisted autofill (pauses before Submit / CAPTCHAs)."""
    from cpc_apply.autofill.playwright_helper import launch_assisted_autofill

    launch_assisted_autofill(job_id, Settings())
