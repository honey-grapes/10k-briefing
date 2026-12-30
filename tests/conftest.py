# Loading fixtures
import json
import pytest
from pathlib import Path
from briefing.parsing.sections import parse_10k

TESTS = Path(__file__).parent
COMPANIES = {
    "NVDA": ("nvda-20260125.htm", "0001045810-26-000021", "0001045810", "NVIDIA CORP"),
    "JNJ": (
        "jnj-20251228.htm",
        "0000200406-26-000016",
        "0000200406",
        "JOHNSON & JOHNSON",
    ),
    "CAT": (
        "cat-20251231.htm",
        "0000018230-26-000008",
        "0000018230",
        "CATERPILLAR INC",
    ),
    "CVS": (
        "cvs-20251231.htm",
        "0000064803-26-000010",
        "0000064803",
        "CVS HEALTH Corp",
    ),
}


# Section parsing
@pytest.fixture(scope="session", params=COMPANIES, ids=list(COMPANIES))
def parsed(request):
    file, accession, cik, _ = COMPANIES[request.param]
    html = (TESTS / "fixtures" / file).read_text(encoding="utf-8")
    return request.param, parse_10k(html, accession=accession, cik=cik)


@pytest.fixture
def expected(parsed):
    ticker, _ = parsed
    return json.loads((TESTS / "expected_results" / f"{ticker}.json").read_text())


# Ticker mapping
@pytest.fixture
def company_filings():
    filings = {}
    for i, (k, v) in enumerate(COMPANIES.items()):
        _, _, cik, title = v
        filings[str(i)] = {"cik_str": str(int(cik)), "ticker": k, "title": title}
    return filings


@pytest.fixture
def cik_map():
    filings_map = {}
    for k, v in COMPANIES.items():
        _, _, cik, title = v
        filings_map[k] = {"cik": cik, "title": title}
    return filings_map
