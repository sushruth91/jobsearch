from __future__ import annotations

import base64
import secrets
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Form, HTTPException, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates

from cpc_apply.config import Settings, load_scoring_rules, load_sources_config
from cpc_apply.db import Database
from cpc_apply.ingestion.manual_import import import_manual_job
from cpc_apply.ingestion.runner import run_all_connectors
from cpc_apply.models import ApplicationStatus
from cpc_apply.scoring.scorer import score_job
from cpc_apply.tailoring.service import generate_packet_for_job

TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or Settings()
    db = Database(cfg.db_path)
    app = FastAPI(title="Chandrika CPC-A & Remote Job Apply Dashboard", version="0.1.0")
    templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

    if cfg.dashboard_password:
        @app.middleware("http")
        async def basic_auth_middleware(request: Request, call_next: Any) -> Response:
            if request.url.path == "/healthz":
                return await call_next(request)
            auth = request.headers.get("Authorization", "")
            if auth.startswith("Basic "):
                try:
                    decoded = base64.b64decode(auth.split(" ", 1)[1]).decode("utf-8")
                    user, pwd = decoded.split(":", 1)
                    if secrets.compare_digest(user, cfg.dashboard_user) and secrets.compare_digest(
                        pwd, cfg.dashboard_password
                    ):
                        return await call_next(request)
                except Exception:
                    pass
            return Response(
                content="Authentication required",
                status_code=401,
                headers={"WWW-Authenticate": 'Basic realm="CPC Job Apply"'},
            )

    @app.get("/healthz")
    def healthz() -> JSONResponse:
        return JSONResponse({"ok": True})

    def _rescore_all() -> int:
        rules = load_scoring_rules(cfg)
        jobs = db.list_jobs(include_excluded=True, limit=5000)
        for j in jobs:
            bd = score_job(j, rules)
            db.save_score(j["id"], bd)
        return len(jobs)

    @app.get("/", response_class=HTMLResponse)
    def index(
        request: Request,
        min_score: int = Query(0, ge=0, le=100),
        track: str = Query(""),
        status: str = Query(""),
        remote_only: bool = Query(False),
        non_phone_only: bool = Query(False),
        include_excluded: bool = Query(False),
    ) -> HTMLResponse:
        jobs = db.list_jobs(
            min_score=min_score,
            track=track or None,
            status=status or None,
            remote_only=remote_only,
            non_phone_only=non_phone_only,
            include_excluded=include_excluded,
        )
        stats = db.get_stats()
        sources = load_sources_config(cfg)
        return templates.TemplateResponse(
            request,
            "index.html",
            {
                "jobs": jobs,
                "stats": stats,
                "watchlist": sources.get("dfw_watchlist_urls", []),
                "filters": {
                    "min_score": min_score,
                    "track": track,
                    "status": status,
                    "remote_only": remote_only,
                    "non_phone_only": non_phone_only,
                    "include_excluded": include_excluded,
                },
                "gemini_enabled": bool(cfg.gemini_api_key),
                "statuses": [s.value for s in ApplicationStatus],
            },
        )

    @app.get("/jobs/{job_id}", response_class=HTMLResponse)
    def job_detail(request: Request, job_id: int) -> HTMLResponse:
        job = db.get_job(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        return templates.TemplateResponse(
            request,
            "job_detail.html",
            {
                "job": job,
                "statuses": [s.value for s in ApplicationStatus],
                "gemini_enabled": bool(cfg.gemini_api_key),
            },
        )

    @app.get("/tracker", response_class=HTMLResponse)
    def tracker(request: Request) -> HTMLResponse:
        stats = db.get_stats()
        all_jobs = db.list_jobs(include_excluded=False, limit=500)
        columns: dict[str, list[dict[str, Any]]] = {
            "shortlisted": [],
            "tailored": [],
            "ready": [],
            "applied": [],
            "interview": [],
            "rejected": [],
        }
        for job in all_jobs:
            st = job.get("status") or "discovered"
            if st in columns:
                columns[st].append(job)
        return templates.TemplateResponse(
            request,
            "tracker.html",
            {"columns": columns, "stats": stats},
        )

    @app.post("/jobs/manual")
    def add_manual_job(
        title: str = Form(...),
        company: str = Form(...),
        url: str = Form(...),
        location: str = Form("Remote"),
        salary_text: str = Form(""),
        description: str = Form(""),
    ) -> RedirectResponse:
        job_id, _ = import_manual_job(
            db,
            title=title,
            company=company,
            url=url,
            location=location,
            description=description,
            salary_text=salary_text or None,
        )
        rules = load_scoring_rules(cfg)
        job = db.get_job(job_id)
        if job:
            db.save_score(job_id, score_job(job, rules))
        return RedirectResponse(url=f"/jobs/{job_id}", status_code=303)

    @app.post("/jobs/{job_id}/tailor")
    def tailor_job(job_id: int) -> RedirectResponse:
        try:
            generate_packet_for_job(db, job_id, settings=cfg, use_gemini=True)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return RedirectResponse(url=f"/jobs/{job_id}", status_code=303)

    @app.post("/jobs/{job_id}/status")
    def update_status_form(
        job_id: int,
        status: str = Form(...),
        notes: str = Form(""),
        follow_up_date: str = Form(""),
    ) -> RedirectResponse:
        db.update_application(
            job_id,
            status=status,
            notes=notes,
            follow_up_date=follow_up_date or None,
        )
        return RedirectResponse(url=f"/jobs/{job_id}", status_code=303)

    @app.post("/actions/fetch")
    async def trigger_fetch() -> RedirectResponse:
        await run_all_connectors(cfg)
        _rescore_all()
        return RedirectResponse(url="/", status_code=303)

    @app.get("/jobs/{job_id}/download/{kind}")
    def download_packet_file(job_id: int, kind: str) -> FileResponse:
        job = db.get_job(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        if kind == "resume":
            path = job.get("resume_docx_path")
        elif kind == "cover":
            path = job.get("cover_letter_docx_path")
        else:
            raise HTTPException(status_code=400, detail="Invalid download kind")
        if not path or not Path(path).exists():
            raise HTTPException(status_code=404, detail="File not generated yet")
        return FileResponse(
            path,
            filename=Path(path).name,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )

    # JSON API endpoints
    @app.get("/api/jobs")
    def api_list_jobs(min_score: int = 0) -> JSONResponse:
        return JSONResponse(db.list_jobs(min_score=min_score))

    @app.get("/api/stats")
    def api_stats() -> JSONResponse:
        return JSONResponse(db.get_stats())

    @app.post("/api/jobs/{job_id}/status")
    async def api_update_status(job_id: int, payload: dict[str, Any]) -> JSONResponse:
        if not db.get_job(job_id):
            raise HTTPException(status_code=404, detail="Job not found")
        status_val = payload.get("status")
        if not status_val:
            raise HTTPException(status_code=400, detail="Missing status")
        db.update_application(
            job_id,
            status=status_val,
            notes=payload.get("notes"),
            follow_up_date=payload.get("follow_up_date"),
        )
        return JSONResponse({"ok": True, "job_id": job_id, "status": status_val})

    return app
