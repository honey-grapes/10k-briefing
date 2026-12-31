# Loading fixtures
import json
import pytest
from pathlib import Path
from briefing.parsing.sections import parse_10k, ParsedFiling
from briefing.storage.db import (
    connect,
    init_db,
)
from briefing.edgar.filings import latest_10k
from briefing.constants import DATA_DIR

TESTS = Path(__file__).parent
COMPANIES = {
    "NVDA": (
        "nvda-20260125.htm",
        "0001045810-26-000021",
        "0001045810",
        "NVIDIA CORP",
        "3674",
    ),
    "JNJ": (
        "jnj-20251228.htm",
        "0000200406-26-000016",
        "0000200406",
        "JOHNSON & JOHNSON",
        "2834",
    ),
    "CAT": (
        "cat-20251231.htm",
        "0000018230-26-000008",
        "0000018230",
        "CATERPILLAR INC",
        "3531",
    ),
    "CVS": (
        "cvs-20251231.htm",
        "0000064803-26-000010",
        "0000064803",
        "CVS HEALTH Corp",
        "5912",
    ),
}


# Section parsing
@pytest.fixture(scope="session", params=COMPANIES, ids=list(COMPANIES))
def parsed(request):
    file, accession, cik, name, sic = COMPANIES[request.param]
    html = (TESTS / "fixtures" / file).read_text(encoding="utf-8")
    return {
        "ticker": request.param,
        "filing": parse_10k(html, accession=accession, cik=cik),
        "name": name,
        "sic": sic,
        "file": file,
    }


@pytest.fixture
def expected(parsed):
    ticker = parsed["ticker"]
    return json.loads((TESTS / "expected_results" / f"{ticker}.json").read_text())


# Ticker mapping
@pytest.fixture
def company_filings():
    filings = {}
    for i, (k, v) in enumerate(COMPANIES.items()):
        _, _, cik, title, _ = v
        filings[str(i)] = {"cik_str": str(int(cik)), "ticker": k, "title": title}
    return filings


@pytest.fixture
def cik_map():
    filings_map = {}
    for k, v in COMPANIES.items():
        _, _, cik, title, _ = v
        filings_map[k] = {"cik": cik, "title": title}
    return filings_map


# SQLite operations
@pytest.fixture
def conn():
    conn = connect(":memory:")
    init_db(conn)
    yield conn
    conn.close()


@pytest.fixture
def parsed_filing(expected):
    return ParsedFiling.model_validate(expected)


@pytest.fixture
def filing_ref(parsed):
    ticker = parsed["ticker"]
    data = json.loads((DATA_DIR / f"{ticker}.json").read_text())
    return latest_10k(data)
