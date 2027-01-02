# 10-K Briefing

Generates plain-language investor briefings from SEC 10-K annual reports with every claim cited back to the filing. Built to compare summarization methods (map-reduce vs. refine) and models, evaluated for faithfulness, number accuracy and coverage, and to serve as a personal research tool for companies in unfamiliar industries.

> **Status: in progress.** The map-reduce pipeline produces a complete, cited briefing for NVIDIA ([example](examples/NVDA-FY2026-map-reduce-gemini-4-hydrogen-low-v1.md)). Refine, XBRL figures, red flags and evaluation are next. See [Roadmap](#roadmap).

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

### Summarization graph (map-reduce)

```mermaid
flowchart TD
    START([Start]) --> RS[record_skipped<br/>note Items that point elsewhere or are missing]
    RS -->|one Send per section| G1[generate_section_summary<br/>Item 1]
    RS --> G2[generate_section_summary<br/>Item 1A]
    RS --> G3[generate_section_summary<br/>Item 7]
    RS --> G4[generate_section_summary<br/>Item 7A]
    RS -.->|no sections| GB
    G1 --> GB[generate_briefing<br/>section points placed by code<br/>LLM writes the overview]
    G2 --> GB
    G3 --> GB
    G4 --> GB
    GB --> A[assemble<br/>Report + Markdown export]
    A --> END([End])
```

Each section branch checks the cache, calls the model, checks the output (citations and figures) and saves it. Branches run in parallel.

| Component            | Tech                                               | Status                             |
| -------------------- | -------------------------------------------------- | ---------------------------------- |
| EDGAR client         | Python, async `httpx`, rate limit and retries      | Working                            |
| Ticker → CIK mapping | SEC `company_tickers.json`, cached locally         | Working                            |
| 10-K section parser  | BeautifulSoup + `lxml`, Pydantic models            | Working on 4 test companies        |
| Summarization        | LangGraph, LangChain chat models (switchable)      | Map-reduce working; refine planned |
| Output checks        | Citation and figure checks in code                 | Working                            |
| Key figures          | XBRL company facts                                 | Planned                            |
| Red-flag rules       | Plain-code text checks                             | Planned                            |
| Storage              | SQLite (companies, filings, sections, summaries)   | Working                            |
| Evaluation           | Own rubric judge, Ragas, blind pairwise comparison | Planned                            |

## Current results

**Section parser** on the latest 10-K of each test company (no warnings for any):

| Company           | Ticker | Industry       | Risk Factors (words) | MD&A (words) | Notes                                                              |
| ----------------- | ------ | -------------- | -------------------- | ------------ | ------------------------------------------------------------------ |
| NVIDIA            | NVDA   | Semiconductors | 17,134               | 4,768        | Financial statements are in Item 15; Items 3 and 8 point elsewhere |
| Johnson & Johnson | JNJ    | Healthcare     | 6,269                | 8,560        | Items 3 and 7A point to other sections                             |
| Caterpillar       | CAT    | Industrials    | 7,869                | 12,632       | Table of contents lacks some links; parser falls back to headings  |
| CVS Health        | CVS    | Healthcare     | 19,940               | 12,917       |                                                                    |

**First briefing** (NVIDIA, map-reduce, Gemini with low thinking, prompt v1): Items 1, 1A, 7 and 7A summarized, plus a 3-point overview; 34 cited points, all citations valid and every figure found in its cited paragraphs. Item 3 is skipped because it points to the notes. The section calls used about 42,000 input and 9,900 output tokens. Full evaluation is next.

## Design decisions

- **Find sections by Item number, not title,** following table-of-contents links with a heading fallback. Items that only point elsewhere ("see Note 18") are flagged, not summarized.
- **Numbers come from XBRL, not the LLM.** Financial figures are placed in the briefing by code; the LLM writes the narrative.
- **Every claim cites its source paragraph, and code checks it.** Citations to paragraphs that don't exist are dropped, and figures missing from the cited paragraphs are flagged.
- **The LLM does only what needs judgment.** Each section call returns claims with paragraph numbers; code adds the Item, assembles the briefing and fills in company details. Only the overview is written across sections.
- **Every LLM output is stored once per setting.** Summaries are keyed by filing, Item, method, model, effort and prompt version, which makes reruns free and comparisons reproducible.
- **Respect SEC fair access:** an identifying `User-Agent`, under 10 requests per second, retries with backoff, and cached filings.

## Roadmap

- [x] EDGAR client: ticker → CIK, submissions, latest 10-K
- [x] 10-K section parser with validation warnings
- [x] Parser tests against saved filings
- [x] SQLite storage for companies, filings, sections and summaries, with tests
- [x] Map-reduce summarization (LangGraph) with citation and figure checks
- [x] Markdown briefing export
- [ ] Red-flag rules
- [ ] Refine summarization, for comparison
- [ ] Key figures and ratios from XBRL
- [ ] Evaluation: faithfulness, rubric scores, pairwise win rate, number accuracy, coverage, cost and speed
- [ ] Results table comparing methods and models
- [ ] Personal-tool features: follow pointer sections to their notes, 10-Q support, year-over-year risk changes, industry primer, simple interface

## Running locally

Requirements: Python (see `.python-version`) and [uv](https://docs.astral.sh/uv/).

```bash
# 1. Install dependencies
uv sync

# 2. Set your SEC User-Agent and model API key
cp .env.example .env          # then fill in SEC_USER_AGENT and GOOGLE_API_KEY

# 3. Fetch and parse the test companies' latest 10-Ks and save them to data/filing.db
uv run python scripts/edgar_smoke_test.py

# 4. Generate a briefing (written to data/briefings/)
uv run python scripts/run_briefing.py

# 5. Run the tests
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
  prompts/v1/          versioned prompt files
  summarize/
    models.py          output models (map output, section summary, overview, briefing, report)
    prompts.py         numbered paragraphs, prompt loading and rendering
    postprocess.py     citation and figure checks
    graph.py           LangGraph map-reduce pipeline
    export.py          Markdown briefing
  storage/
    files.py           local file cache
    schema.sql         SQLite tables
    db.py              save and read companies, filings, sections, summaries
scripts/
  edgar_smoke_test.py  fetches, parses and stores the test companies
  summarization.py     summarizes sections one at a time, without the graph (for debugging)
  run_briefing.py      generates a full briefing for one company with the LangGraph pipeline
examples/              sample briefings
tests/                 parser, EDGAR, storage and post-processing tests
```

## Disclaimer

Uses public SEC filings only. This is a research and summarization tool, not investment advice.
