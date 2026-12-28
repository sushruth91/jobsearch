from __future__ import annotations

import re
from typing import Any

from cpc_apply.config import Settings, load_candidate_profile
from cpc_apply.db import Database
from cpc_apply.models import JobTrack, TailoredPacket
from cpc_apply.tailoring.docx_export import (
    export_cover_letter_docx,
    export_tailored_resume_docx,
)
from cpc_apply.tailoring.llm_adapter import polish_cover_letter_with_gemini
from cpc_apply.tailoring.templates import build_screening_qa, render_cover_letter


def _slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", (value or "").lower()).strip("_")[:32] or "job"


def generate_packet_for_job(
    db: Database,
    job_id: int,
    settings: Settings | None = None,
    use_gemini: bool = True,
) -> TailoredPacket:
    cfg = settings or Settings()
    profile = load_candidate_profile(cfg)
    job = db.get_job(job_id)
    if not job:
        raise ValueError(f"Job ID {job_id} not found")

    breakdown: dict[str, Any] = job.get("breakdown") or {}
    track_val = job.get("recommended_track") or JobTrack.CPC_CODING.value
    track = JobTrack(track_val)
    matched_keywords: list[str] = breakdown.get("matched_keywords") or []

    draft_letter = render_cover_letter(profile, job, track, matched_keywords)
    final_letter = draft_letter
    used_gemini = False
    if use_gemini and cfg.gemini_api_key:
        final_letter, used_gemini = polish_cover_letter_with_gemini(
            api_key=cfg.gemini_api_key,
            model=cfg.gemini_model,
            profile=profile,
            job=job,
            track=track,
            draft_cover_letter=draft_letter,
        )

    qa_answers = build_screening_qa(profile, job, track)

    folder = cfg.generated_dir / f"{job_id}_{_slug(job['company'])}"
    resume_path = folder / f"Chandrika_Nagaraj_Resume_{track.value}.docx"
    cover_path = folder / f"Chandrika_Nagaraj_Cover_Letter_{_slug(job['company'])}.docx"

    export_tailored_resume_docx(resume_path, profile, track, matched_keywords)
    export_cover_letter_docx(cover_path, profile, job, final_letter)

    packet = TailoredPacket(
        job_id=job_id,
        track=track,
        resume_docx_path=str(resume_path),
        cover_letter_docx_path=str(cover_path),
        cover_letter_text=final_letter,
        qa_answers=qa_answers,
        used_gemini=used_gemini,
    )
    db.save_packet(packet)
    return packet
