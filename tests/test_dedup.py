from cpc_apply.ingestion.base import build_fingerprint, detect_remote, normalize_url


def test_normalize_url_strips_tracking_params():
    raw = "https://Jobs.Example.com/apply/123/?utm_source=linkedin&job=42&gh_src=abc#top"
    assert normalize_url(raw) == "https://jobs.example.com/apply/123?job=42"


def test_fingerprint_collapses_cross_board_duplicates():
    fp1 = build_fingerprint("Baylor Scott & White", "Medical Coder (CPC-A)", "Remote - US", True)
    fp2 = build_fingerprint("baylor scott & white", "Medical Coder CPC-A", "Anywhere Remote", True)
    assert fp1 == fp2


def test_detect_remote():
    assert detect_remote("Medical Coder - Remote", "United States") is True
    assert detect_remote("Claims Processor", "Dallas, TX", "Hybrid on-site role") is False
