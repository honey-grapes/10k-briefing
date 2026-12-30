import briefing.constants as c


class EdgarError(Exception):
    """Something went wrong talking to EDGAR."""


class FilingNotFound(EdgarError):
    """The company has no filing of the requested type"""


def map_ticker_to_cik(data: dict) -> dict:
    cik_map = {}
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
