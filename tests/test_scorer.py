from cpc_apply.config import load_scoring_rules
from cpc_apply.models import JobTrack
from cpc_apply.scoring.scorer import score_job


def test_remote_cpc_a_entry_level_scores_high():
    rules = load_scoring_rules()
    job = {
        "title": "Medical Coder (CPC-A Apprentice Friendly)",
        "location": "Remote - US",
        "is_remote": True,
        "salary_text": "$22 - $26/hr",
        "description": (
            "Entry-level remote outpatient coder. AAPC CPC-A welcome, 0-1 years experience. "
            "ICD-10-CM, CPT, HCPCS, E&M, modifiers, NCCI edits, HIPAA compliance. Non-phone back-office."
        ),
    }
    bd = score_job(job, rules)
    assert not bd.excluded
    assert bd.recommended_track == JobTrack.CPC_CODING
    assert bd.is_non_phone_signal is True
    assert bd.is_fixed_pay_signal is True
    assert bd.total >= 80


def test_non_phone_backoffice_data_entry_scores_well():
    rules = load_scoring_rules()
    job = {
        "title": "Remote Data Entry & Back-Office Operations Specialist",
        "location": "Remote",
        "is_remote": True,
        "salary_text": "$46,000 base salary",
        "description": (
            "Non-phone role focused on documentation review, Excel, SQL reporting, "
            "and high attention to detail. Fixed W-2 full-time salary, no cold calling."
        ),
    }
    bd = score_job(job, rules)
    assert not bd.excluded
    assert bd.recommended_track == JobTrack.NON_PHONE_BACKOFFICE_DATA
    assert bd.is_non_phone_signal is True
    assert bd.is_fixed_pay_signal is True
    assert bd.total >= 70


def test_commission_only_and_non_dfw_excluded():
    rules = load_scoring_rules()
    job = {
        "title": "Insurance Representative",
        "location": "Boston, MA",
        "is_remote": False,
        "description": "100% commission-only with unlimited earning potential and outbound calls.",
    }
    bd = score_job(job, rules)
    assert bd.excluded is True
    assert bd.total == 0
    assert len(bd.exclude_reasons) >= 2


def test_phone_heavy_role_penalized():
    rules = load_scoring_rules()
    job = {
        "title": "Claims Support Specialist",
        "location": "Remote",
        "is_remote": True,
        "salary_text": "$20/hr",
        "description": "High-volume call center handling inbound calls and outbound calls with strict handle time.",
    }
    bd = score_job(job, rules)
    assert bd.penalties > 0
    assert bd.is_non_phone_signal is False
