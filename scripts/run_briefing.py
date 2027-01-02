import logging
import sqlite3
from datetime import date
from dotenv import load_dotenv
from contextlib import closing
from briefing.summarize.graph import State, build_graph
from briefing.summarize.prompts import render_prompt
from briefing.summarize.export import briefing_filename, write_markdown, to_markdown
from briefing.storage.db import connect, init_db, get_sections
from briefing.constants import SECTIONS_TO_SUMMARIZE, DB, BRIEFINGS_DIR

log = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)
load_dotenv()


def init_state(
    conn: sqlite3.Connection,
    ticker: str,
    model: str,
    effort: str,
    prompt_version: str,
    method: str,
    sys_prompt: str,
) -> State:
    filing = conn.execute(
        """SELECT * FROM companies JOIN filings USING (cik) WHERE ticker = ? ORDER BY filed_date DESC LIMIT 1;""",
        (ticker,),
    ).fetchone()
    if not filing:
        raise ValueError(f"{ticker} not in database; run the ingest script first")

    cik = filing["cik"]
    name = filing["name"]
    fiscal_year = filing["fiscal_year"]
    accession = filing["accession"]
    filed_date = filing["filed_date"]
    sections = get_sections(conn, accession)
    sections_to_summarize = tuple(
        s for s in sections if s.item in SECTIONS_TO_SUMMARIZE
    )
    return {
        "cik": cik,
        "ticker": ticker,
        "name": name,
        "fiscal_year": fiscal_year,
        "filed_date": filed_date,
        "accession": accession,
        "method": method,
        "model": model,
        "effort": effort,
        "prompt_version": prompt_version,
        "sys_prompt": sys_prompt,
        "sections_to_summarize": sections_to_summarize,
        "section_summaries": [],
        "briefing": None,
        "skipped": {},
        "warnings": [],
        "report": None,
    }


def main() -> None:
    ticker = "NVDA"
    model = "google_genai:gemini-4-hydrogen"
    effort = "low"  # Options: "minimal", "low", "medium", "high", "xhigh"
    prompt_version = "v1"
    sys_prompt = render_prompt("system", prompt_version)
    method = "map-reduce"

    with closing(connect(DB)) as conn:
        init_db(conn)
        init = init_state(
            conn, ticker, model, effort, prompt_version, method, sys_prompt
        )

    graph = build_graph().compile()
    result = graph.invoke(init)
    report = result["report"]
    name = briefing_filename(report, method, model, effort, prompt_version)
    write_markdown(
        to_markdown(
            report,
            {
                "method": method,
                "model": model,
                "effort": effort,
                "prompt_version": prompt_version,
            },
        ),
        BRIEFINGS_DIR / name,
    )
    print(result["report"].model_dump_json(indent=2))


if __name__ == "__main__":
    main()
