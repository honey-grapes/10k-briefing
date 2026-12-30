import httpx
import asyncio
import json
from datetime import datetime, timedelta
from pathlib import Path
from briefing.config import HEADERS
import briefing.constants as c
from briefing.parsing.sections import parse_10k
import logging

# Script specific constants
PROJECT_ROOT = Path(__file__).resolve().parents[1]
FIXTURES = PROJECT_ROOT / "tests" / "fixtures"
RESULTS = PROJECT_ROOT / "tests" / "expected_results"
COMPANIES = ["NVDA", "JNJ", "CAT", "CVS"]
log = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class EdgarError(Exception):
    """Something went wrong talking to EDGAR."""


class FilingNotFound(EdgarError):
    """The company has no filing of the requested type"""


# Helpers
async def fetch_data(client: httpx.AsyncClient, uri: str) -> httpx.Response:
    res = await client.get(uri, timeout=c.TIMEOUT, follow_redirects=True)
    res.raise_for_status()
    return res


def is_stale(path: Path, days: int = c.STALE) -> bool:
    age = datetime.now() - datetime.fromtimestamp(path.stat().st_mtime)
    return age > timedelta(days=days)


def _save_file(file: Path, data: dict, mode="x") -> None:
    path = Path(file)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, mode, encoding="utf-8") as f:
        if path.suffix.lower() in {".htm", ".html"}:
            f.write(str(data))
        else:
            json.dump(data, f, indent=4)


def write_file(file: Path, data: dict, overwrite=False) -> None:
    try:
        _save_file(file, data, mode="x")
    except FileExistsError:
        target_json = Path(file)
        is_stale = is_stale(target_json)
        if overwrite or is_stale:
            _save_file(file, data, mode="w")


def open_file(file: Path) -> dict:
    try:
        with open(file, "r", encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        data = {}
    return data


def map_ticker_to_cik(data: dict) -> dict:
    cik_map = {}
    # Don't need guards for KeyError because format is predictable from EDGAR
    for _, v in data.items():
        formatted_cik = str(v["cik_str"]).zfill(c.CIK_LEN)
        cik_map[v["ticker"]] = {"cik": formatted_cik, "title": v["title"]}
    return cik_map


def latest_10k(raw: dict) -> dict:
    if not raw:
        raise EdgarError("Empty submission response")
    recent = raw["filings"]["recent"]
    keys = c.FILING_KEYS
    combined = [
        dict(zip(keys, row)) for row in zip(*(recent[k] for k in keys), strict=True)
    ]
    filtered = [r for r in combined if r["form"] == "10-K"]
    if not filtered:
        raise FilingNotFound(f"No 10-K in recent filings for CIK {raw['cik']}")
    return max(filtered, key=lambda r: r["filingDate"])


async def process_company(
    client: httpx.AsyncClient, ticker: str, company_info: dict
) -> None:
    cik = company_info["cik"]
    res = await fetch_data(client, f"{c.FILING_URI}CIK{cik}.json")
    submission = res.json()
    write_file(c.DATA_DIR / f"{ticker}.json", submission, True)

    # GET 10k
    filing = latest_10k(submission)
    cleaned_accession = filing["accessionNumber"].replace("-", "")
    doc = filing["primaryDocument"]
    api_url = f"{c.DOC_URI}{int(cik)}/{cleaned_accession}/{doc}"
    res = await fetch_data(client, api_url)
    file_name = filing["primaryDocument"]
    parsed = parse_10k(res.text, filing["accessionNumber"], cik)
    write_file(FIXTURES / file_name, res.text, True)
    write_file(RESULTS / f"{ticker}.json", parsed.model_dump(), True)


async def main() -> None:
    async with httpx.AsyncClient(headers=HEADERS, timeout=c.TIMEOUT) as client:
        # Get Ticker to CIK map
        if not c.CIK_MAP.is_file() or is_stale(c.CIK_MAP):
            res = await fetch_data(client, c.TICKER_MAP, True)
            formatted_cik_map = map_ticker_to_cik(res.json())
            write_file(c.CIK_MAP, formatted_cik_map)

        # Get company filings
        cik_map = open_file(c.CIK_MAP)
        for ticker in COMPANIES:
            try:
                company_info = cik_map[ticker]
                await process_company(client, ticker, company_info)
            except (EdgarError, httpx.HTTPError, KeyError) as e:
                log.warning("Skipping %s: %s", ticker, e)


if __name__ == "__main__":
    asyncio.run(main())
