import re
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
BRIEFINGS_DIR: Final = PROJECT_ROOT / "data" / "briefings"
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
SECTIONS_TO_SUMMARIZE: Final = ("1", "1A", "3", "7", "7A")

# Summarization
PACKAGE_ROOT: Final = PROJECT_ROOT / "src" / "briefing"
PROMPT_PATH: Final = PACKAGE_ROOT / "prompts"
PROMPT_PREFIX: Final = "map_item_"
MAX_CLAIM_WORDS: Final = 60
NUMERIC_REGEX: Final = re.compile(
    r"""
(?:
    # Branch 1: Accounting parentheses
    \(
        \s*(?:[-+−])?\s*
        (?:(?:US|C|A|HK)?[\$€£¥]|\b(?:USD|EUR|GBP|JPY|CAD)\b)?\s*
        (?:(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?|\.\d+)
        \s*
        (?:%|(?:hundred|thousand|million|billion|trillion|MM|bn|tn|[KMBT]|bps?|pp|pts|x|shares?|/share|per\s+share)\b)?
    \s*\)
|
    # Branch 2: Standard numeric financial values
    (?:[-+−])?\s*
    (?:(?:US|C|A|HK)?[\$€£¥]|\b(?:USD|EUR|GBP|JPY|CAD)\b)?\s*
    (?:(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?|\.\d+)
    \s*
    (?:%|(?:hundred|thousand|million|billion|trillion|MM|bn|tn|[KMBT]|bps?|pp|pts|x|shares?|/share|per\s+share)\b)?
|
    # Branch 3: Word-based amounts
    \b(?:a|an)\s+(?:hundred|thousand|million|billion|trillion)\b
)
""",
    flags=re.VERBOSE | re.IGNORECASE,
)
NOT_FIGURES: Final = re.compile(
    r"""
    \bItems?\s+\d+[A-D]?\b
    | \b(?:10-K|10-Q|8-K)\b
    | \bfiscal(?:\s+years?)?\s+\d{4}(?:\s*[-–]\s*\d{2,4})?\b   # fiscal 2026, fiscal years 2025-2026
    | \bFY\s?\d{2,4}\b                                           # FY2026, FY26
    """,
    flags=re.VERBOSE | re.IGNORECASE,
)
