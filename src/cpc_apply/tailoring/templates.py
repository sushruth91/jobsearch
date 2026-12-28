from __future__ import annotations

from typing import Any

from jinja2 import Template

from cpc_apply.models import JobTrack

COVER_LETTER_TEMPLATE = Template(
    """Dear {{ company }} Hiring Team,

I am writing to express my strong interest in the {{ title }} position{% if is_remote %} (Remote){% elif location %} in {{ location }}{% endif %}. As a Dallas-based {{ cert_title }} (achieved {{ cert_date }}) with hands-on experience in healthcare data validation, regulatory compliance, and high-accuracy documentation review, I am eager to contribute immediately to your team.

{% if track == "cpc_coding" -%}
Through my AAPC CPC-A certification, I have built solid proficiency in ICD-10-CM, CPT (10000–60000 surgical series, E/M, Radiology, Pathology/Lab, and Medicine), HCPCS Level II, modifier usage, NCCI edits, and CMS/HIPAA guidelines. Combined with my prior role at Encloud Services validating real-time HL7 and EDI 835 claims/remittance transactions, I bring both accurate coding fundamentals and a clear understanding of compliant reimbursement workflows.
{% elif track == "rcm_healthcare_data" -%}
At Encloud Services in Dallas, I processed and validated real-time healthcare transaction files including HL7 clinical messages and EDI 835 remittance/claims data using Rhapsody Integration Engine, while building HIPAA-aligned ETL pipelines in Azure Databricks and audit dashboards in Power BI. Pairing this practical Revenue Cycle experience with my newly earned AAPC CPC-A certification allows me to identify discrepancies accurately and maintain high data integrity.
{% else -%}
In my prior roles at Encloud Services and Mansha Software, I maintained high-accuracy workflows across SQL Server, Excel, Power BI reporting dashboards, automated tracking/billing workflows, and strict compliance documentation. I thrive in structured, non-phone back-office environments where precision, consistency, confidentiality (HIPAA), and independent execution matter most.
{% endif -%}

{% if matched_keywords -%}
Key areas of alignment with your posting include: {{ matched_keywords | join(", ") }}.
{% endif %}

I am authorized to work in the United States without sponsorship and am available to start promptly. Thank you for considering my application—I would welcome the opportunity to discuss how my accuracy, analytical mindset, and healthcare background can support {{ company }}.

Sincerely,
{{ full_name }}
{{ phone }} | {{ email }}
{{ location_home }}
"""
)


def render_cover_letter(
    profile: dict[str, Any],
    job: dict[str, Any],
    track: JobTrack,
    matched_keywords: list[str],
) -> str:
    cert = profile.get("certification", {})
    return COVER_LETTER_TEMPLATE.render(
        company=job.get("company", "your organization"),
        title=job.get("title", "this role"),
        location=job.get("location", ""),
        is_remote=bool(job.get("is_remote")),
        cert_title=cert.get("title", "AAPC CPC-A"),
        cert_date=cert.get("achieved_date", "December 2026"),
        track=track.value,
        matched_keywords=matched_keywords[:8],
        full_name=profile.get("full_name", "Chandrika Nagaraj"),
        phone=profile.get("phone", ""),
        email=profile.get("email", ""),
        location_home=profile.get("location", "Dallas, TX"),
    ).strip()


def build_screening_qa(
    profile: dict[str, Any],
    job: dict[str, Any],
    track: JobTrack,
) -> dict[str, str]:
    defaults = profile.get("screening_defaults", {})
    why_fit_map = {
        JobTrack.CPC_CODING: (
            f"I earned my AAPC CPC-A in December 2026 and bring formal training in ICD-10-CM, CPT, "
            f"HCPCS Level II, and E&M coding alongside prior healthcare claims/EDI 835 validation experience "
            f"at Encloud Services. I am excited to apply compliant coding guidelines accurately at {job.get('company')}."
        ),
        JobTrack.RCM_HEALTHCARE_DATA: (
            f"I combine an AAPC CPC-A certification with hands-on experience validating HL7 and EDI 835 "
            f"claims/remittance data, SQL auditing, and Power BI reporting dashboards—making me well suited "
            f"for {job.get('title')} at {job.get('company')}."
        ),
        JobTrack.NON_PHONE_BACKOFFICE_DATA: (
            f"I bring an MBA, strong attention to detail, and hands-on experience in SQL Server, Excel, "
            f"Power BI, ETL validation, and HIPAA-aligned documentation review. I excel in independent, "
            f"accuracy-driven remote back-office roles like {job.get('title')}."
        ),
    }
    return {
        "Are you legally authorized to work in the United States?": defaults.get(
            "are_you_authorized_to_work_us", "Yes"
        ),
        "Will you now or in the future require visa sponsorship?": defaults.get(
            "will_you_require_sponsorship", "No"
        ),
        "What is your medical coding certification status?": defaults.get(
            "are_you_aapc_certified", "AAPC CPC-A (achieved December 2026)"
        ),
        "Location (City, State)": defaults.get("location_city_state", "Dallas, TX"),
        "Are you comfortable working remotely / non-phone productivity targets?": defaults.get(
            "comfort_with_non_phone_productivity_targets", "Yes"
        ),
        f"Why are you interested in {job.get('company')}?": why_fit_map[track],
    }
