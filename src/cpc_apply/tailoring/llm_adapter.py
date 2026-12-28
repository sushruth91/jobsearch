from __future__ import annotations

from typing import Any

from cpc_apply.models import JobTrack


def polish_cover_letter_with_gemini(
    *,
    api_key: str,
    model: str,
    profile: dict[str, Any],
    job: dict[str, Any],
    track: JobTrack,
    draft_cover_letter: str,
) -> tuple[str, bool]:
    """Optionally polish the Jinja2 cover letter using Gemini API.

    Strictly instructs the model to preserve factual accuracy and never invent credentials or dates.
    Falls back cleanly to the Jinja2 draft on missing key or any API error.
    """
    if not api_key:
        return draft_cover_letter, False

    try:
        from google import genai
    except ImportError:
        return draft_cover_letter, False

    prompt = f"""You are editing a cover letter draft for {profile.get('full_name')}.
Job Title: {job.get('title')}
Company: {job.get('company')}
Track: {track.value}
Job Description Excerpt:
{(job.get('description') or '')[:1800]}

STRICT RULES:
1. Keep ONLY facts present in the draft below (AAPC CPC-A achieved December 2026, Dallas TX, authorized to work in US without sponsorship, Encloud Services HL7/EDI 835/Rhapsody/Databricks/Power BI, REVA Assistant Professor, Mansha Software SQL/ASP.NET/C#, MBA/BBM).
2. Do NOT claim full CPC without "-A", do NOT invent years of medical coding employment, and do NOT add placeholders like [Date] or [Manager Name].
3. Tighten phrasing, improve natural flow, and stay under 260 words. Return only the final cover letter text.

DRAFT:
{draft_cover_letter}
"""
    try:
        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(model=model, contents=prompt)
        text = (response.text or "").strip()
        if text and "{{" not in text and "}}" not in text and len(text) > 120:
            return text, True
    except Exception:
        return draft_cover_letter, False

    return draft_cover_letter, False
