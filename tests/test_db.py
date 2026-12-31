import pytest
import sqlite3
from pathlib import Path
from briefing.storage.db import save_company, save_filing, save_sections, get_sections

TESTS = Path(__file__).parent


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
