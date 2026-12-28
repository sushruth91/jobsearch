from __future__ import annotations

from pathlib import Path
from typing import Any

from cpc_apply.config import Settings, load_candidate_profile
from cpc_apply.db import Database


def launch_assisted_autofill(job_id: int, settings: Settings | None = None) -> None:
    """Open a headed Chromium browser, fill standard contact/upload fields where present,
    and ALWAYS pause for human review, CAPTCHA completion, and final Submit.
    """
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError(
            "Playwright is not installed. Run: pip install -e '.[autofill]' && playwright install chromium"
        ) from exc

    cfg = settings or Settings()
    db = Database(cfg.db_path)
    profile: dict[str, Any] = load_candidate_profile(cfg)
    job = db.get_job(job_id)
    if not job:
        raise ValueError(f"Job ID {job_id} not found")

    url = job["canonical_url"]
    first_name, *rest = profile["full_name"].split()
    last_name = " ".join(rest)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        context = browser.new_context()
        page = context.new_page()
        page.goto(url, wait_until="domcontentloaded", timeout=45000)

        # Best-effort fill for common Greenhouse / Lever / standard HTML fields
        field_map = [
            ('input[name*="first_name" i], input[id*="first_name" i]', first_name),
            ('input[name*="last_name" i], input[id*="last_name" i]', last_name),
            ('input[name="name" i], input[placeholder*="Full name" i]', profile["full_name"]),
            ('input[type="email"], input[name*="email" i]', profile["email"]),
            ('input[type="tel"], input[name*="phone" i]', profile["phone"]),
            ('input[name*="location" i], input[placeholder*="City" i]', profile["location"]),
        ]
        for selector, value in field_map:
            try:
                loc = page.locator(selector).first
                if loc.count() > 0 and loc.is_visible():
                    loc.fill(value, timeout=2000)
            except Exception:
                pass

        # Attach tailored resume if a file input is visible
        resume_path = job.get("resume_docx_path")
        if resume_path and Path(resume_path).exists():
            try:
                file_input = page.locator('input[type="file"]').first
                if file_input.count() > 0:
                    file_input.set_input_files(resume_path, timeout=3000)
            except Exception:
                pass

        print("\n[Assisted Autofill] Browser is open and common fields were pre-filled.")
        print("Review every field, complete any screening questions or CAPTCHAs, and click Submit manually.")
        input("Press Enter here when finished to close the browser window...")
        browser.close()
