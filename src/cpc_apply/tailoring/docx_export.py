from __future__ import annotations

from pathlib import Path
from typing import Any

from docx import Document
from docx.shared import Inches, Pt

from cpc_apply.models import JobTrack


def _add_heading(doc: Document, text: str) -> None:
    para = doc.add_paragraph()
    para.paragraph_format.space_before = Pt(8)
    para.paragraph_format.space_after = Pt(2)
    run = para.add_run(text.upper())
    run.bold = True
    run.font.size = Pt(10.5)


def export_tailored_resume_docx(
    output_path: Path,
    profile: dict[str, Any],
    track: JobTrack,
    matched_keywords: list[str],
) -> Path:
    """Create a clean, single-column ATS-safe .docx resume tailored to the target track."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc = Document()

    for section in doc.sections:
        section.top_margin = Inches(0.6)
        section.bottom_margin = Inches(0.6)
        section.left_margin = Inches(0.65)
        section.right_margin = Inches(0.65)

    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(9.5)

    # Header
    name_p = doc.add_paragraph()
    name_p.paragraph_format.space_after = Pt(2)
    name_run = name_p.add_run(profile["full_name"])
    name_run.bold = True
    name_run.font.size = Pt(16)

    contact_p = doc.add_paragraph(
        f"{profile['phone']}  |  {profile['email']}  |  {profile['location']}  |  US Work Authorized (No Sponsorship Needed)"
    )
    contact_p.paragraph_format.space_after = Pt(6)

    # Objective
    _add_heading(doc, "Professional Summary")
    obj = profile["objective"].get(track.value) or profile["objective"]["cpc_coding"]
    doc.add_paragraph(obj)

    # Certification
    cert = profile["certification"]
    _add_heading(doc, "Certification")
    p_cert = doc.add_paragraph()
    r = p_cert.add_run(f"{cert['title']} — {cert['issuer']}")
    r.bold = True
    p_cert.add_run(f"  |  Achieved {cert['achieved_date']}")

    # Skills ordered by track priority
    _add_heading(doc, "Core Skills & Expertise")
    if track == JobTrack.NON_PHONE_BACKOFFICE_DATA:
        ordered_skills = list(profile["data_and_rcm_skills"]) + list(profile["coding_skills"][:6])
    elif track == JobTrack.RCM_HEALTHCARE_DATA:
        ordered_skills = list(profile["data_and_rcm_skills"][:5]) + list(profile["coding_skills"])
    else:
        ordered_skills = list(profile["coding_skills"]) + list(profile["data_and_rcm_skills"][:4])

    for skill in ordered_skills:
        bp = doc.add_paragraph(skill, style="List Bullet")
        bp.paragraph_format.space_after = Pt(1)

    if matched_keywords:
        kw_p = doc.add_paragraph()
        kw_p.paragraph_format.space_before = Pt(3)
        kw_label = kw_p.add_run("Job-Aligned Keywords: ")
        kw_label.bold = True
        kw_p.add_run(", ".join(matched_keywords[:12]))

    # Experience
    _add_heading(doc, "Experience")
    for role in profile["experience"]:
        rp = doc.add_paragraph()
        rp.paragraph_format.space_before = Pt(4)
        rp.paragraph_format.space_after = Pt(1)
        title_run = rp.add_run(f"{role['title']} — {role['company']}")
        title_run.bold = True
        rp.add_run(f" ({role['location']})  |  {role['dates']}")
        for hl in role["highlights"]:
            hp = doc.add_paragraph(hl, style="List Bullet")
            hp.paragraph_format.space_after = Pt(1)

    # Education
    _add_heading(doc, "Education")
    for edu in profile["education"]:
        ep = doc.add_paragraph()
        ep.paragraph_format.space_after = Pt(1)
        deg_r = ep.add_run(edu["degree"])
        deg_r.bold = True
        ep.add_run(f" — {edu['institution']}, {edu['location']} | {edu['year']}")

    doc.save(output_path)
    return output_path


def export_cover_letter_docx(
    output_path: Path,
    profile: dict[str, Any],
    job: dict[str, Any],
    cover_letter_text: str,
) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc = Document()
    for section in doc.sections:
        section.top_margin = Inches(0.8)
        section.bottom_margin = Inches(0.8)
        section.left_margin = Inches(0.85)
        section.right_margin = Inches(0.85)
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(10.5)

    hdr = doc.add_paragraph()
    hr = hdr.add_run(profile["full_name"])
    hr.bold = True
    hr.font.size = Pt(14)
    doc.add_paragraph(f"{profile['phone']} | {profile['email']} | {profile['location']}")
    doc.add_paragraph(f"Re: {job.get('title')} — {job.get('company')}")

    for block in cover_letter_text.split("\n\n"):
        clean = block.strip()
        if clean:
            doc.add_paragraph(clean)

    doc.save(output_path)
    return output_path
