# 10-K Briefing

Generates plain-language investor briefings from SEC 10-K annual reports with every claim cited back to the filing. Built to compare summarization methods (map-reduce vs. refine) and models, evaluated for faithfulness, number accuracy and coverage, and to serve as a personal research tool for companies in unfamiliar industries.

> **Status: in progress.** Fetching filings from SEC EDGAR and splitting 10-Ks into their Items works on four test companies, and the results are stored in SQLite with tests for each step. Summarization, XBRL figures and evaluation are next. See [Roadmap](#roadmap).

## Why

Reading a 10-K for a company in an unfamiliar industry (healthcare, industrials) takes hours, and analyst reports aren't always available. This tool aims to get from a ticker to an informed first view quickly: what the business does, what changed, the company-specific risks, and the red flags worth checking, with links back to the source so every statement can be verified. It helps read filings; it doesn't make investment decisions.

## Architecture

```mermaid
flowchart TD
    T[Ticker] --> C[CIK lookup<br/>cached company_tickers.json]
    C --> S[Submissions API<br/>latest 10-K]
    S --> H[10-K HTML<br/>EDGAR Archives]
    H --> P[Section parser<br/>split by Item]
    P --> M[Summarize<br/>map-reduce / refine, LangGraph]
    S --> X[XBRL company facts<br/>key figures]
    P --> R[Red-flag rules<br/>material weakness, going concern]
    M --> B[Investor briefing<br/>with citations]
    X --> B
    R --> B
    B --> E[Evaluation<br/>faithfulness, accuracy, coverage]
```

| Component            | Tech                                               | Status                      |
| -------------------- | -------------------------------------------------- | --------------------------- |
| EDGAR client         | Python, async `httpx`, rate limit and retries      | Working                     |
| Ticker → CIK mapping | SEC `company_tickers.json`, cached locally         | Working                     |
| 10-K section parser  | BeautifulSoup + `lxml`, Pydantic models            | Working on 4 test companies |
| Summarization        | LangGraph, LangChain chat models (switchable)      | In Progress                 |
| Key figures          | XBRL company facts                                 | Planned                     |
| Red-flag rules       | Plain-code text checks                             | Planned                     |
| Storage              | SQLite (companies, filings, sections)              | Working                     |
| Evaluation           | Own rubric judge, Ragas, blind pairwise comparison | Planned                     |

## Current results

The section parser on the latest 10-K of each test company (no warnings for any):

| Company           | Ticker | Industry       | Risk Factors (words) | MD&A (words) | Notes                                                             |
| ----------------- | ------ | -------------- | -------------------- | ------------ | ----------------------------------------------------------------- |
| NVIDIA            | NVDA   | Semiconductors | 17,134               | 4,768        | Financial statements are in Item 15; Item 8 points there          |
| Johnson & Johnson | JNJ    | Healthcare     | 6,269                | 8,560        | Items 3 and 7A point to other sections                            |
| Caterpillar       | CAT    | Industrials    | 7,869                | 12,632       | Table of contents lacks some links; parser falls back to headings |
| CVS Health        | CVS    | Healthcare     | 19,940               | 12,917       |                                                                   |

## Design decisions

- **Find sections by Item number, not title.** Titles are worded differently across companies; Item numbers are standard. Sections are located by following the table of contents links, with a heading-match fallback for Items the links miss.
- **Detect sections that point elsewhere.** Many Items just say "see Note 18" or "incorporated by reference." These are flagged rather than summarized.
- **Numbers come from XBRL, not the LLM.** Financial figures are taken from EDGAR's structured data and placed in the briefing by code; the LLM writes only the narrative.
- **Every claim cites its source paragraph,** so faithfulness can be checked automatically and by hand.
- **Rules instead of summaries where a summary isn't needed.** Red flags like "material weakness" or going-concern doubt are found with text checks that show the matched sentence.
- **Respect SEC fair access.** Requests identify the sender with a `User-Agent`, are rate-limited to stay under 10 per second and retried with backoff on 429 and 5xx responses; filings are cached because they never change.
- **SQLite keyed by accession number.** Each filing is stored once under its SEC accession number, with foreign keys enforced; re-running the pipeline updates companies and sections instead of duplicating them. Raw HTML stays on disk and the database stores its path.

## Roadmap

- [x] EDGAR client: ticker → CIK, submissions, latest 10-K
- [x] 10-K section parser with validation warnings
- [x] Parser tests against saved filings
- [x] SQLite storage for companies, filings and sections, with tests
- [ ] SQLite storage for summaries and evaluations
- [ ] Section summaries with map-reduce and refine (LangGraph)
- [ ] Key figures and ratios from XBRL
- [ ] Red-flag rules
- [ ] Evaluation: faithfulness, rubric scores, pairwise win rate, number accuracy, coverage, cost and speed
- [ ] Results table comparing methods and models
- [ ] Personal-tool features: industry primer, year-over-year risk changes, simple interface

## Running locally

Requirements: Python (see `.python-version`) and [uv](https://docs.astral.sh/uv/).

```bash
# 1. Install dependencies
uv sync

# 2. Set your SEC User-Agent (name and contact email)
cp .env.example .env          # then fill in SEC_USER_AGENT

# 3. Fetch and parse the test companies' latest 10-Ks and save them to data/filing.db
uv run python scripts/edgar_smoke_test.py

# 4. Run the tests
uv run pytest
```

## Repository layout

```
src/briefing/
  config.py            settings from .env (User-Agent)
  constants.py         EDGAR URLs, paths, required Items
  edgar/
    client.py          async EDGAR client with rate limit and retries
    errors.py          EdgarError, FilingNotFound, TickerNotFound
    tickers.py         ticker → CIK mapping, cached locally
    filings.py         submissions, latest 10-K, filing HTML
  parsing/sections.py  10-K section parser
  storage/
    files.py           local file cache
    schema.sql         SQLite tables
    db.py              connect, save and read companies, filings, sections
scripts/
  edgar_smoke_test.py  fetches, parses and stores the test companies
tests/                 parser, EDGAR and storage tests with saved 10-K fixtures
```

## Disclaimer

Uses public SEC filings only. This is a research and summarization tool, not investment advice.
