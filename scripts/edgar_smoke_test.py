import httpx
import asyncio
import logging
import sqlite3
from contextlib import closing

from pathlib import Path

from briefing.config import HEADERS
import briefing.constants as c
from briefing.parsing.sections import parse_10k
from briefing.edgar.client import EdgarClient
from briefing.edgar.errors import EdgarError, TickerNotFound
from briefing.edgar.filings import latest_10k, fetch_10k_html, fetch_submissions
from briefing.edgar.tickers import load_cik_map, lookup
from briefing.storage.files import write_file
from briefing.storage.db import (
    connect,
    init_db,
    save_company,
    save_filing,
    save_sections,
)

# Script specific constants
PROJECT_ROOT = Path(__file__).resolve().parents[1]
FIXTURES = PROJECT_ROOT / "tests" / "fixtures"
RESULTS = PROJECT_ROOT / "tests" / "expected_results"
COMPANIES = ["NVDA", "JNJ", "CAT", "CVS"]
log = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


# Helpers
async def process_company(
    client: EdgarClient, conn: sqlite3.Connection, ticker: str, company_info: dict
) -> None:
    cik = company_info["cik"]
    submission = await fetch_submissions(client, cik)
    write_file(c.DATA_DIR / f"{ticker}.json", submission, True)
    # GET 10k
    filing = latest_10k(submission)
    html_data = await fetch_10k_html(client, cik, filing)
    file_name = filing.primaryDocument
    parsed = parse_10k(html_data, filing.accessionNumber, cik)
    write_file(FIXTURES / file_name, html_data, True)
    write_file(RESULTS / f"{ticker}.json", parsed.model_dump(), True)
    html_path = c.DATA_DIR / "html" / filing.accessionNumber / filing.primaryDocument
    write_file(html_path, html_data, True)
    save_company(conn, cik, ticker, company_info["title"], submission.get("sic"))
    save_filing(conn, cik, filing, html_path)
    save_sections(conn, parsed)


async def main() -> None:
    client = EdgarClient(HEADERS)
    with closing(connect(c.DB)) as conn:
        init_db(conn)
        async with client:
            await load_cik_map(client)
            for ticker in COMPANIES:
                try:
                    company_info = lookup(ticker)
                    await process_company(client, conn, ticker, company_info)
                except (
                    EdgarError,
                    httpx.HTTPError,
                    TickerNotFound,
                    FileNotFoundError,
                    sqlite3.Error,
                ) as e:
                    log.warning("Skipping %s: %s", ticker, e)


if __name__ == "__main__":
    asyncio.run(main())
