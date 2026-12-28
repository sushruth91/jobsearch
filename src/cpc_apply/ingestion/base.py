from __future__ import annotations

import hashlib
import re
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from bs4 import BeautifulSoup

TRACKING_PARAMS_PREFIXES = ("utm_", "fbclid", "gclid", "mc_", "ref", "source", "gh_src", "lever-")


def strip_html(html_text: str) -> str:
    if not html_text:
        return ""
    if "<" not in html_text:
        return html_text.strip()
    soup = BeautifulSoup(html_text, "html.parser")
    text = soup.get_text(separator="\n")
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return "\n".join(lines)


def normalize_url(url: str) -> str:
    if not url:
        return ""
    parsed = urlparse(url.strip())
    kept_params = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=False)
        if not k.lower().startswith(TRACKING_PARAMS_PREFIXES)
    ]
    cleaned = parsed._replace(
        scheme=parsed.scheme.lower() or "https",
        netloc=parsed.netloc.lower(),
        path=parsed.path.rstrip("/") or "/",
        query=urlencode(sorted(kept_params)),
        fragment="",
    )
    return urlunparse(cleaned)


def _norm_token(value: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", " ", (value or "").lower()).strip()
    return re.sub(r"\s+", " ", cleaned)


def build_fingerprint(company: str, title: str, location: str, is_remote: bool) -> str:
    loc_bucket = "remote" if is_remote else _norm_token(location)[:30]
    raw = f"{_norm_token(company)}|{_norm_token(title)}|{loc_bucket}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def detect_remote(title: str, location: str, description: str = "") -> bool:
    blob = f"{title} {location}".lower()
    if any(tok in blob for tok in ("remote", "work from home", "wfh", "telecommute", "virtual")):
        return True
    desc_head = (description or "")[:400].lower()
    return any(tok in desc_head for tok in ("100% remote", "fully remote", "work from home"))
