import sqlite3
import json
from pathlib import Path
from datetime import datetime
from briefing.edgar.filings import FilingRef
from briefing.parsing.sections import ParsedFiling, Section


def connect(path: Path | str) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(
        Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
    )


def save_company(
    conn: sqlite3.Connection, cik: str, ticker: str, name: str, sic: str | None
) -> None:
    with conn:
        conn.execute(
            """INSERT INTO companies (cik, ticker, name, sic) VALUES (?, ?, ?, ?)
            ON CONFLICT(cik)
            DO UPDATE SET ticker = excluded.ticker, name = excluded.name, sic = excluded.sic;""",
            (cik, ticker, name, sic),
        )


def save_filing(
    conn: sqlite3.Connection, cik: str, ref: FilingRef, html_path: Path
) -> None:
    with conn:
        accession = ref.accessionNumber
        form = ref.form
        filed_date = ref.filingDate.isoformat()
        period_of_report = ref.reportDate.isoformat()
        fiscal_year = ref.reportDate.year
        conn.execute(
            """INSERT INTO filings (accession, cik, form, filed_date, period_of_report,
            fiscal_year, html_path) VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(accession)
            DO NOTHING;""",
            (
                accession,
                cik,
                form,
                filed_date,
                period_of_report,
                fiscal_year,
                html_path.as_posix(),
            ),
        )


def save_sections(conn: sqlite3.Connection, parsed: ParsedFiling) -> None:
    with conn:
        accession = parsed.accession
        rows = [
            {
                "accession": accession,
                "item": s.item,
                "title": s.title,
                "paragraphs": json.dumps(s.paragraphs),
                "word_count": s.word_count,
                "refers_elsewhere": s.refers_elsewhere,
            }
            for s in parsed.sections.values()
        ]
        conn.executemany(
            """INSERT INTO sections (accession, item, title, paragraphs, word_count,
            refers_elsewhere) VALUES (:accession, :item, :title, :paragraphs, :word_count, :refers_elsewhere)
            ON CONFLICT(accession, item)
            DO UPDATE SET title = excluded.title, paragraphs = excluded.paragraphs, word_count = excluded.word_count, refers_elsewhere = excluded.refers_elsewhere;""",
            rows,
        )


def get_sections(conn: sqlite3.Connection, accession: str) -> list[Section]:
    rows = conn.execute(
        "SELECT * FROM sections WHERE accession = ? ORDER BY rowid", (accession,)
    ).fetchall()
    return [
        Section(
            item=r["item"],
            title=r["title"],
            paragraphs=json.loads(r["paragraphs"]),
            word_count=r["word_count"],
            refers_elsewhere=bool(r["refers_elsewhere"]),
        )
        for r in rows
    ]
