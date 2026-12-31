# Check filing processing
import pytest
from briefing.edgar.filings import latest_10k
from briefing.edgar.errors import EdgarError, FilingNotFound


def submissions(forms, dates):
    n = len(forms)
    return {
        "cik": "1",
        "filings": {
            "recent": {
                "accessionNumber": [f"a{i}" for i in range(n)],
                "filingDate": dates,
                "reportDate": dates,
                "form": forms,
                "primaryDocument": [f"d{i}.htm" for i in range(n)],
            }
        },
    }


def test_picks_newest_10k():
    data = submissions(
        ["10-Q", "10-K", "10-K"], ["2026-05-01", "2026-02-01", "2025-02-01"]
    )
    assert latest_10k(data).accessionNumber == "a1"


def test_no_10k_raises():
    with pytest.raises(FilingNotFound):
        latest_10k(submissions(["10-Q", "8-K"], ["2026-05-01", "2026-04-01"]))


def test_no_submissions():
    with pytest.raises(EdgarError):
        latest_10k({})
