# Chandrika Nagaraj — CPC-A & Remote Job Application System

Local, privacy-first job discovery, multi-track scoring, tailoring, and assisted-application dashboard.

## Supported Tracks
1. **CPC-A Medical Coding** (Remote US & Dallas/DFW)
2. **Healthcare RCM & Data** (Claims processing, EDI 835 / HL7, Prior Auth back-office, Coding QA)
3. **Non-Phone Remote Back-Office & Data** (Data entry, document processing, data quality/reconciliation, SQL/Power BI/Excel reporting)

Scoring prioritizes **fixed base pay** (hourly/salaried W-2), penalizes/excludes **phone-heavy call-center or sales roles**, and excludes **commission-only** postings.

## Quick Start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

cp .env.example .env  # Optional: add API keys (Adzuna, USAJobs, JSearch, Gemini)

# 1. Fetch jobs from configured APIs & public ATS boards
python -m cpc_apply fetch

# 2. Score all jobs against Chandrika's profile
python -m cpc_apply score

# 3. Generate tailored DOCX resume variants, cover letters & Q&A for top matches
python -m cpc_apply tailor --min-score 60

# 4. Launch local web dashboard at http://127.0.0.1:8000
python -m cpc_apply serve
```

## Optional Assisted Autofill
Install Playwright once if you want headed browser autofill on supported ATS forms (always pauses before CAPTCHAs and final Submit):

```bash
pip install -e ".[autofill]"
playwright install chromium
python -m cpc_apply apply <JOB_ID>
```
