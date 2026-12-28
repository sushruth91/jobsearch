from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class JobTrack(str, Enum):
    CPC_CODING = "cpc_coding"
    RCM_HEALTHCARE_DATA = "rcm_healthcare_data"
    NON_PHONE_BACKOFFICE_DATA = "non_phone_backoffice_data"


class ApplicationStatus(str, Enum):
    DISCOVERED = "discovered"
    SHORTLISTED = "shortlisted"
    TAILORED = "tailored"
    READY = "ready"
    APPLIED = "applied"
    INTERVIEW = "interview"
    REJECTED = "rejected"
    ARCHIVED = "archived"


class RawJob(BaseModel):
    source: str
    external_id: str | None = None
    title: str
    company: str
    location: str = "Remote"
    is_remote: bool = False
    url: str
    description: str = ""
    salary_min: float | None = None
    salary_max: float | None = None
    salary_text: str | None = None
    employment_type: str | None = None
    posted_at: str | None = None
    raw_metadata: dict[str, Any] = Field(default_factory=dict)


class ScoreBreakdown(BaseModel):
    total: int = Field(ge=0, le=100)
    location_score: int = 0
    track_score: int = 0
    experience_score: int = 0
    skills_score: int = 0
    compensation_score: int = 0
    penalties: int = 0
    excluded: bool = False
    exclude_reasons: list[str] = Field(default_factory=list)
    recommended_track: JobTrack = JobTrack.CPC_CODING
    track_label: str = "CPC-A Medical Coding"
    is_non_phone_signal: bool = False
    is_fixed_pay_signal: bool = False
    matched_keywords: list[str] = Field(default_factory=list)
    missing_keywords: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class TailoredPacket(BaseModel):
    job_id: int
    track: JobTrack
    resume_docx_path: str
    cover_letter_docx_path: str
    cover_letter_text: str
    qa_answers: dict[str, str]
    used_gemini: bool = False
    generated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
