from typing import Final
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
TICKER_MAP: Final = "https://www.sec.gov/files/company_tickers.json"
FILING_URI: Final = "https://data.sec.gov/submissions/"
XBRL_URI: Final = "https://data.sec.gov/api/xbrl/"
DOC_URI: Final = "https://www.sec.gov/Archives/edgar/data/"
CONCEPT: Final = "companyconcept"
FACTS: Final = "companyfacts"
DB: Final = PROJECT_ROOT / "data" / "filing.db"
DATA_DIR: Final = PROJECT_ROOT / "data" / "raw"
CIK_MAP: Final = DATA_DIR / "cik_map.json"
TIMEOUT: Final = 30
CIK_LEN: Final = 10
STALE: Final = 30
FILING_KEYS: Final = (
    "accessionNumber",
    "filingDate",
    "reportDate",
    "form",
    "primaryDocument",
)
REQUIRED_ITEMS: Final = ("1", "1A", "3", "7", "7A", "9", "9A")
