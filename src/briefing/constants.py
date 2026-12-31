from typing import Final
from pathlib import Path

# Requests
TICKER_MAP: Final = "https://www.sec.gov/files/company_tickers.json"
FILING_URI: Final = "https://data.sec.gov/submissions/"
XBRL_URI: Final = "https://data.sec.gov/api/xbrl/"
DOC_URI: Final = "https://www.sec.gov/Archives/edgar/data/"
CONCEPT: Final = "companyconcept"
FACTS: Final = "companyfacts"

# Retries
TIMEOUT: Final = 30  # 30 seconds
RETRIES: Final = 5
RATE_LIMIT: Final = 8  # 8 requests per second
BACKOFF: Final = 0.3  # 0.3 * (2 ** n) seconds before request
RETRY_STATUS: Final = (429, 502, 503, 504)

# Paths
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DB: Final = PROJECT_ROOT / "data" / "filing.db"
DATA_DIR: Final = PROJECT_ROOT / "data" / "raw"
CIK_MAP: Final = DATA_DIR / "cik_map.json"
CIK_LEN: Final = 10  # 10 characters for CIK
STALE: Final = 30  # 30 days

# Filings
FILING_KEYS: Final = (
    "accessionNumber",
    "filingDate",
    "reportDate",
    "form",
    "primaryDocument",
)
REQUIRED_ITEMS: Final = ("1", "1A", "3", "7", "7A", "9", "9A")
