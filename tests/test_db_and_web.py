from pathlib import Path

from fastapi.testclient import TestClient

from cpc_apply.config import Settings, load_scoring_rules
from cpc_apply.db import Database
from cpc_apply.ingestion.manual_import import import_manual_job
from cpc_apply.scoring.scorer import score_job
from cpc_apply.web.app import create_app


def test_web_dashboard_and_status_api(tmp_path: Path):
    cfg = Settings(
        cpc_data_dir=str(tmp_path / "data"),
        cpc_db_path=str(tmp_path / "data" / "jobs.db"),
        gemini_api_key="",
    )
    db = Database(cfg.db_path)
    job_id, _ = import_manual_job(
        db,
        title="Remote Data Entry Specialist",
        company="CorroHealth",
        url="https://example.com/jobs/999?utm_source=indeed",
        location="Remote",
        description="Non-phone data entry and SQL reconciliation. Fixed salary.",
        salary_text="$48,000/yr",
    )
    job = db.get_job(job_id)
    assert job is not None
    db.save_score(job_id, score_job(job, load_scoring_rules(cfg)))

    app = create_app(cfg)
    client = TestClient(app)

    res_index = client.get("/")
    assert res_index.status_code == 200
    assert "Remote Data Entry Specialist" in res_index.text

    res_detail = client.get(f"/jobs/{job_id}")
    assert res_detail.status_code == 200
    assert "CorroHealth" in res_detail.text

    res_api = client.post(
        f"/api/jobs/{job_id}/status",
        json={"status": "applied", "notes": "Submitted via portal"},
    )
    assert res_api.status_code == 200
    assert res_api.json()["status"] == "applied"

    updated = db.get_job(job_id)
    assert updated is not None
    assert updated["status"] == "applied"
    assert updated["applied_at"] is not None


def test_optional_basic_auth_protects_hosted_dashboard(tmp_path: Path):
    cfg = Settings(
        cpc_data_dir=str(tmp_path / "data"),
        cpc_db_path=str(tmp_path / "data" / "jobs.db"),
        dashboard_user="chandrika",
        dashboard_password="secret-password",
    )
    client = TestClient(create_app(cfg))
    assert client.get("/healthz").status_code == 200
    assert client.get("/").status_code == 401
    assert client.get("/", auth=("chandrika", "wrong")).status_code == 401
    assert client.get("/", auth=("chandrika", "secret-password")).status_code == 200
