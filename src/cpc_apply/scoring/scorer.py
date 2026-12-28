from __future__ import annotations

import re
from typing import Any

from cpc_apply.models import JobTrack, ScoreBreakdown

EXPERIENCE_RE = re.compile(r"(\d+)\s*\+?\s*(?:-\s*\d+\s*)?years?", re.IGNORECASE)
SALARY_NUMBER_RE = re.compile(r"\$\s*\d{2,3}(?:,\d{3})*(?:\.\d{2})?\s*(?:/\s*hr|per hour|an hour|annually|per year|/yr)?", re.IGNORECASE)


def _contains_any(text: str, phrases: list[str]) -> list[str]:
    low = text.lower()
    return [p for p in phrases if p.lower() in low]


def _contains_unnegated(text: str, phrases: list[str]) -> list[str]:
    """Match phrases only when not directly negated (e.g. 'no cold calling')."""
    low = text.lower()
    hits: list[str] = []
    negations = ("no ", "not ", "zero ", "without ", "never ")
    for phrase in phrases:
        p = phrase.lower()
        idx = low.find(p)
        while idx != -1:
            prefix = low[max(0, idx - 12) : idx]
            if not any(prefix.endswith(neg) for neg in negations):
                hits.append(phrase)
                break
            idx = low.find(p, idx + len(p))
    return hits


def _extract_required_years(desc: str) -> int | None:
    low = desc.lower()
    if any(p in low for p in ("no experience", "entry level", "entry-level", "cpc-a", "apprentice", "0-1 year", "0 - 1 year")):
        return 0
    years: list[int] = []
    for match in EXPERIENCE_RE.finditer(low):
        val = int(match.group(1))
        if 0 < val <= 15:
            start = max(0, match.start() - 40)
            ctx = low[start : match.end() + 20]
            if any(w in ctx for w in ("require", "minimum", "at least", "experience", "must have")):
                years.append(val)
    return min(years) if years else None


def score_job(job: dict[str, Any], rules: dict[str, Any]) -> ScoreBreakdown:
    title = (job.get("title") or "").strip()
    desc = (job.get("description") or "").strip()
    location = (job.get("location") or "").strip()
    is_remote = bool(job.get("is_remote"))
    salary_text = (job.get("salary_text") or "").strip()
    employment_type = (job.get("employment_type") or "").strip()

    title_low = f" {title.lower()} "
    full_text = f"{title}\n{location}\n{salary_text}\n{employment_type}\n{desc}".lower()

    weights = rules.get("weights", {})
    location_max = int(weights.get("location_max", 25))
    track_max = int(weights.get("track_fit_max", 25))
    exp_max = int(weights.get("experience_max", 15))
    skills_max = int(weights.get("skills_max", 20))
    comp_max = int(weights.get("compensation_max", 15))

    exclude_reasons: list[str] = []
    notes: list[str] = []

    # 1. Hard excludes
    bad_titles = _contains_any(title_low, rules.get("hard_exclude_title_phrases", []))
    if bad_titles:
        exclude_reasons.append(f"Excluded role title: {', '.join(bad_titles[:3])}")

    bad_bodies = _contains_any(full_text, rules.get("hard_exclude_body_phrases", []))
    if bad_bodies:
        exclude_reasons.append(f"Excluded requirement: {', '.join(bad_bodies[:2])}")

    commission_hits = _contains_any(full_text, rules.get("commission_only_phrases", []))
    if commission_hits:
        exclude_reasons.append(f"Commission-only pay detected: {', '.join(commission_hits[:2])}")

    # 2. Location score
    remote_hits = _contains_any(f"{title} {location}", rules.get("remote_keywords", []))
    dfw_hits = _contains_any(f"{title} {location}", rules.get("dfw_keywords", []))
    if is_remote or remote_hits:
        location_score = location_max
        notes.append("Remote position")
    elif dfw_hits:
        location_score = max(0, location_max - 3)
        notes.append(f"Dallas/DFW area ({dfw_hits[0].title()})")
    else:
        location_score = 0
        exclude_reasons.append(f"Outside Remote / Dallas-DFW target area ({location})")

    # 3. Track fit score
    tracks_cfg: dict[str, Any] = rules.get("tracks", {})
    best_track = JobTrack.CPC_CODING
    best_track_label = "CPC-A Medical Coding"
    best_track_score = 0
    for track_key, cfg in tracks_cfg.items():
        t_hits = _contains_any(title, cfg.get("title_keywords", []))
        b_hits = _contains_any(full_text, cfg.get("body_bonus", []))
        raw_score = 0
        if t_hits:
            raw_score += 18
        raw_score += min(10, len(b_hits) * 2)
        if track_key == "cpc_coding" and ("cpc-a" in full_text or "apprentice" in full_text):
            raw_score += 5
        raw_score = min(track_max, raw_score)
        if raw_score > best_track_score:
            best_track_score = raw_score
            best_track = JobTrack(track_key)
            best_track_label = cfg.get("label", track_key)

    if best_track_score > 0:
        notes.append(f"Best track: {best_track_label}")
    else:
        notes.append("Weak direct track match")

    # 4. Experience fit (newly certified CPC-A / < 2 years)
    max_req_years = rules.get("max_required_years")
    req_years = _extract_required_years(desc)
    if req_years is None:
        exp_score = int(round(exp_max * 0.7))
    elif req_years <= 1:
        exp_score = exp_max
        notes.append("Newly certified / 0–1 yr friendly")
    elif req_years == 2:
        exp_score = int(round(exp_max * 0.65))
        notes.append("Asks ~2 years experience")
    else:
        exp_score = -10
        notes.append(f"Requires {req_years}+ years experience")
        if max_req_years is not None and req_years > int(max_req_years):
            exclude_reasons.append(f"Requires {req_years}+ years experience (max allowed: {max_req_years})")

    # 5. Skills overlap
    skills_list = rules.get("skills_keywords", [])
    matched_kw = sorted(set(_contains_any(full_text, skills_list)))
    missing_kw = [k for k in ("icd-10", "cpt", "hcpcs", "sql", "power bi") if k not in matched_kw]
    skills_score = min(skills_max, len(matched_kw) * 3)

    # 6. Fixed base pay signal
    fixed_pay_hits = _contains_any(full_text, rules.get("fixed_pay_phrases", []))
    has_salary_value = bool(
        job.get("salary_min") or job.get("salary_max") or salary_text or SALARY_NUMBER_RE.search(desc)
    )
    is_fixed_pay = (has_salary_value or bool(fixed_pay_hits)) and not bool(commission_hits)
    if has_salary_value:
        comp_score = comp_max
        notes.append("Fixed base pay / salary disclosed")
    elif fixed_pay_hits:
        comp_score = int(round(comp_max * 0.65))
        notes.append("Fixed/W-2 employment language detected")
    else:
        comp_score = 4

    # 7. Non-phone bonus / phone-heavy penalty (ignoring negated phrases like "no cold calling")
    phone_hits = _contains_unnegated(full_text, rules.get("phone_penalty_phrases", []))
    non_phone_hits = _contains_any(full_text, rules.get("non_phone_bonus_phrases", []))
    penalties = 0
    is_non_phone = False
    if non_phone_hits and not phone_hits:
        is_non_phone = True
        notes.append("Non-phone / back-office signal")
    elif phone_hits:
        penalties += min(35, len(phone_hits) * 15)
        notes.append(f"Phone-heavy warning: {', '.join(phone_hits[:2])}")
    else:
        # Pure coding / back-office tracks are typically non-phone
        is_non_phone = best_track in (JobTrack.CPC_CODING, JobTrack.NON_PHONE_BACKOFFICE_DATA)

    raw_total = location_score + best_track_score + exp_score + skills_score + comp_score - penalties
    total = max(0, min(100, raw_total))
    excluded = len(exclude_reasons) > 0

    return ScoreBreakdown(
        total=0 if excluded else total,
        location_score=location_score,
        track_score=best_track_score,
        experience_score=exp_score,
        skills_score=skills_score,
        compensation_score=comp_score,
        penalties=penalties,
        excluded=excluded,
        exclude_reasons=exclude_reasons,
        recommended_track=best_track,
        track_label=best_track_label,
        is_non_phone_signal=is_non_phone,
        is_fixed_pay_signal=is_fixed_pay,
        matched_keywords=matched_kw,
        missing_keywords=missing_kw[:5],
        notes=notes,
    )
