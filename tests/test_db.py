import pytest
import sqlite3
from pathlib import Path
from briefing.storage.db import (
    save_company,
    save_filing,
    save_sections,
    get_sections,
    get_summary,
    save_summary,
)
from briefing.summarize.models import (
    Citation,
    Metadata,
    Point,
    SectionSummary,
    SummaryDetails,
)

TESTS = Path(__file__).parent
KEY = {
    "item": "1A",
    "method": "map-reduce",
    "model": "google_genai:gemini-4-hydrogen",
    "effort": "low",
    "prompt_version": "v1",
}


def save_all(conn, parsed, parsed_filing, filing_ref):
    ticker, data, name, sic, file = (
        parsed["ticker"],
        parsed["filing"],
        parsed["name"],
        parsed["sic"],
        parsed["file"],
    )
    path = TESTS / "fixtures" / file
    save_company(conn, data.cik, ticker, name, sic)
    save_filing(conn, data.cik, filing_ref, path)
    save_sections(conn, parsed_filing)
    return path


def test_db_round_trip(conn, parsed, parsed_filing, filing_ref):
    ticker, data, name, sic = (
        parsed["ticker"],
        parsed["filing"],
        parsed["name"],
        parsed["sic"],
    )
    path = save_all(conn, parsed, parsed_filing, filing_ref)
    # company
    company = conn.execute(
        """SELECT * FROM companies WHERE cik = ?;""", (data.cik,)
    ).fetchone()
    assert company["cik"] == data.cik
    assert company["ticker"] == ticker
    assert company["name"] == name
    assert company["sic"] == sic
    # filing
    accession = filing_ref.accessionNumber
    filing = conn.execute(
        """SELECT * FROM filings WHERE accession = ?;""", (accession,)
    ).fetchone()
    assert filing["accession"] == accession
    assert filing["cik"] == data.cik
    assert filing["form"] == filing_ref.form
    assert filing["filed_date"] == str(filing_ref.filingDate)
    assert filing["period_of_report"] == str(filing_ref.reportDate)
    assert filing["fiscal_year"] == filing_ref.reportDate.year
    assert filing["html_path"] == str(path)
    # sections
    assert get_sections(conn, accession) == list(parsed_filing.sections.values())


# Idempotency test
def test_db_idempotency(conn, parsed, parsed_filing, filing_ref):
    save_all(conn, parsed, parsed_filing, filing_ref)
    save_all(conn, parsed, parsed_filing, filing_ref)
    data = parsed["filing"]
    accession = filing_ref.accessionNumber
    companies = conn.execute(
        """SELECT * FROM companies WHERE cik = ?;""", (data.cik,)
    ).fetchall()
    filings = conn.execute(
        """SELECT * FROM filings WHERE accession = ?;""", (accession,)
    ).fetchall()
    sections = get_sections(conn, accession)
    assert len(companies) == 1
    assert len(filings) == 1
    assert len(sections) == len(parsed_filing.sections)


# Foreign key test
def test_db_foreign_key(conn, parsed, parsed_filing, filing_ref):
    data, file = parsed["filing"], parsed["file"]
    path = TESTS / "fixtures" / file
    with pytest.raises(sqlite3.IntegrityError):
        save_filing(conn, data.cik, filing_ref, path)
    with pytest.raises(sqlite3.IntegrityError):
        save_sections(conn, parsed_filing)


@pytest.fixture
def accession(conn, parsed, parsed_filing, filing_ref):
    # A saved filing, so the foreign key on summaries.accession is satisfied
    save_all(conn, parsed, parsed_filing, filing_ref)
    return filing_ref.accessionNumber


def make_metadata(**overrides) -> Metadata:
    values = {
        "method": KEY["method"],
        "model": KEY["model"],
        "effort": KEY["effort"],
        "prompt_version": KEY["prompt_version"],
        "latency_s": 12.5,
        "input_tokens": 22325,
        "output_tokens": 2613,
        "reasoning_tokens": 2025,
    }
    values.update(overrides)
    return Metadata(**values)


def make_summary(
    claim: str = "Two customers made up 22% and 14% of revenue.",
) -> SectionSummary:
    return SectionSummary(
        item=KEY["item"],
        points=[Point(claim=claim, citations=[Citation(item="1A", paragraph=157)])],
    )


def save(conn, accession, metadata=None, summary=None, warnings=None, item=KEY["item"]):
    save_summary(
        conn,
        accession,
        item,
        (summary or make_summary()).model_dump_json(),
        metadata or make_metadata(),
        warnings if warnings is not None else ["1A: [P999] out of range"],
    )


def lookup(conn, accession, **overrides):
    key = {**KEY, **overrides}
    return get_summary(
        conn,
        accession,
        key["item"],
        key["method"],
        key["model"],
        key["effort"],
        key["prompt_version"],
    )


def test_summary_round_trip(conn, accession):
    save(conn, accession)
    result = lookup(conn, accession)
    assert result == SummaryDetails(
        summary=make_summary(),
        metadata=make_metadata(),
        warnings=["1A: [P999] out of range"],
    )


def test_get_summary_missing_returns_none(conn, accession):
    assert lookup(conn, accession) is None


@pytest.mark.parametrize(
    "field, value",
    [
        ("item", "7"),
        ("method", "refine"),
        ("model", "other-model"),
        ("effort", "high"),
        ("prompt_version", "v2"),
    ],
)
def test_cache_miss_when_any_key_differs(conn, accession, field, value):
    save(conn, accession)
    assert lookup(conn, accession, **{field: value}) is None


def test_saving_twice_keeps_first(conn, accession):
    save(conn, accession, warnings=["first"])
    save(conn, accession, warnings=["second"], summary=make_summary("Different claim."))
    rows = conn.execute("SELECT COUNT(*) FROM summaries").fetchone()[0]
    result = lookup(conn, accession)
    assert rows == 1
    assert result.warnings == ["first"]
    assert result.summary == make_summary()


def test_different_effort_is_a_separate_run(conn, accession):
    save(conn, accession)
    save(conn, accession, metadata=make_metadata(effort="high"))
    rows = conn.execute("SELECT COUNT(*) FROM summaries").fetchone()[0]
    assert rows == 2
    assert lookup(conn, accession, effort="high").metadata.effort == "high"


def test_empty_warnings_round_trip(conn, accession):
    save(conn, accession, warnings=[])
    assert lookup(conn, accession).warnings == []


def test_summary_requires_saved_filing(conn):
    with pytest.raises(sqlite3.IntegrityError):
        save(conn, "0000000000-00-000000")
    assert conn.execute("SELECT COUNT(*) FROM summaries").fetchone()[0] == 0
