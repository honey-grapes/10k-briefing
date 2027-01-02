import sqlite3
import json
import uuid
from pathlib import Path
from datetime import datetime
from briefing.edgar.filings import FilingRef
from briefing.parsing.sections import ParsedFiling, Section
from briefing.summarize.models import (
    SectionSummary,
    Metadata,
    SummaryDetails,
    OverviewDetails,
    Overview,
)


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


def save_summary(
    conn: sqlite3.Connection,
    accession: str,
    item: str,
    summary: str,
    metadata: Metadata,
    warnings: list[str],
) -> None:
    with conn:
        conn.execute(
            """INSERT INTO summaries (
            accession,item,method,
            model,effort,prompt_version,
            summary,warnings,input_tokens,output_tokens,
            reasoning_tokens,latency_s) VALUES (?, ?, ?, ?, ?, ?,?, ?, ?, ?, ?, ?)
                    ON CONFLICT(accession, item, method, model, effort, prompt_version)
                    DO NOTHING;""",
            (
                accession,
                item,
                metadata.method,
                metadata.model,
                metadata.effort,
                metadata.prompt_version,
                summary,
                json.dumps(warnings),
                metadata.input_tokens,
                metadata.output_tokens,
                metadata.reasoning_tokens,
                metadata.latency_s,
            ),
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


def get_summary(
    conn: sqlite3.Connection,
    accession: str,
    item: str,
    method: str,
    model: str,
    effort: str,
    prompt_version: str,
) -> SummaryDetails | None:
    summary = conn.execute(
        """SELECT * FROM summaries WHERE
            accession = ?
            AND item = ?
            AND method = ?
            AND model = ?
            AND effort = ?
            AND prompt_version = ?""",
        (accession, item, method, model, effort, prompt_version),
    ).fetchone()

    if not summary:
        return None

    return SummaryDetails(
        summary=SectionSummary.model_validate_json(summary["summary"]),
        metadata=Metadata(
            method=method,
            model=model,
            effort=effort,
            prompt_version=prompt_version,
            latency_s=summary["latency_s"],
            input_tokens=summary["input_tokens"],
            output_tokens=summary["output_tokens"],
            reasoning_tokens=summary["reasoning_tokens"],
        ),
        warnings=json.loads(summary["warnings"]),
    )


def get_overview(
    conn: sqlite3.Connection,
    accession: str,
    item: str,
    method: str,
    model: str,
    effort: str,
    prompt_version: str,
) -> OverviewDetails | None:
    overview = conn.execute(
        """SELECT * FROM summaries WHERE
            accession = ?
            AND item = ?
            AND method = ?
            AND model = ?
            AND effort = ?
            AND prompt_version = ?""",
        (accession, item, method, model, effort, prompt_version),
    ).fetchone()

    if not overview:
        return None

    return OverviewDetails(
        overview=Overview.model_validate_json(overview["summary"]),
        metadata=Metadata(
            method=method,
            model=model,
            effort=effort,
            prompt_version=prompt_version,
            latency_s=overview["latency_s"],
            input_tokens=overview["input_tokens"],
            output_tokens=overview["output_tokens"],
            reasoning_tokens=overview["reasoning_tokens"],
        ),
        warnings=json.loads(overview["warnings"]),
    )
