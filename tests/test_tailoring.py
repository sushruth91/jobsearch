from pathlib import Path

from docx import Document

from cpc_apply.config import Settings, load_scoring_rules
from cpc_apply.db import Database
from cpc_apply.ingestion.manual_import import import_manual_job
from cpc_apply.scoring.scorer import score_job
from cpc_apply.tailoring.service import generate_packet_for_job


def test_generate_packet_creates_clean_docx_with_cpc_a(tmp_path: Path):
    cfg = Settings(
        cpc_data_dir=str(tmp_path / "data"),
        cpc_db_path=str(tmp_path / "data" / "jobs.db"),
        gemini_api_key="",
    )
    db = Database(cfg.db_path)
    job_id, is_new = import_manual_job(
        db,
        title="Outpatient Medical Coder (CPC-A)",
        company="UT Southwestern",
        url="https://jobs.utsouthwestern.edu/job/123",
        location="Dallas, TX",
        description="Looking for CPC-A with ICD-10-CM, CPT, HCPCS, and EDI 835 familiarity.",
        salary_text="$24/hr",
    )
    assert is_new is True
    job = db.get_job(job_id)
    assert job is not None
    db.save_score(job_id, score_job(job, load_scoring_rules(cfg)))

    packet = generate_packet_for_job(db, job_id, settings=cfg, use_gemini=False)
    assert packet.used_gemini is False
    assert "{{" not in packet.cover_letter_text
    assert "CPC-A" in packet.cover_letter_text
    assert "no sponsorship" in packet.cover_letter_text.lower() or "without sponsorship" in packet.cover_letter_text.lower()

    resume_doc = Document(packet.resume_docx_path)
    resume_text = "\n".join(p.text for p in resume_doc.paragraphs)
    assert "Chandrika Nagaraj" in resume_text
    assert "CPC-A" in resume_text

    cover_doc = Document(packet.cover_letter_docx_path)
    cover_text = "\n".join(p.text for p in cover_doc.paragraphs)
    assert "UT Southwestern" in cover_text
