import briefing.constants as c
from briefing.edgar.errors import FilingNotFound, EdgarError
from briefing.edgar.client import EdgarClient
from pydantic import BaseModel
from datetime import date


class FilingRef(BaseModel):
    accessionNumber: str
    filingDate: date
    reportDate: date
    form: str
    primaryDocument: str


async def fetch_submissions(client: EdgarClient, cik: str) -> dict:
    res = await client.fetch_data(f"{c.FILING_URI}CIK{cik}.json")
    return res.json()


def latest_10k(submission: dict) -> FilingRef:
    if not submission:
        raise EdgarError("Empty submission response")
    recent = submission["filings"]["recent"]
    keys = c.FILING_KEYS
    combined = [
        dict(zip(keys, row)) for row in zip(*(recent[k] for k in keys), strict=True)
    ]
    filtered = [r for r in combined if r["form"] == "10-K"]
    if not filtered:
        raise FilingNotFound(f"No 10-K in recent filings for CIK {submission['cik']}")
    latest = max(filtered, key=lambda r: r["filingDate"])
    return FilingRef.model_validate(latest)


async def fetch_10k_html(client: EdgarClient, cik: str, filing: FilingRef) -> str:
    cleaned_accession = filing.accessionNumber.replace("-", "")
    doc = filing.primaryDocument
    api_url = f"{c.DOC_URI}{int(cik)}/{cleaned_accession}/{doc}"
    res = await client.fetch_data(api_url)
    return res.text
