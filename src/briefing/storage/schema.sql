PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS companies (
  cik     TEXT PRIMARY KEY,   -- padded to 10 digits
  ticker  TEXT NOT NULL,
  name    TEXT NOT NULL,
  sic     TEXT
);

CREATE TABLE IF NOT EXISTS filings (
  accession         TEXT PRIMARY KEY,
  cik               TEXT NOT NULL REFERENCES companies(cik),
  form              TEXT NOT NULL,
  filed_date        TEXT NOT NULL,   -- ISO date
  period_of_report  TEXT NOT NULL,
  fiscal_year       INTEGER NOT NULL,
  html_path         TEXT NOT NULL,   -- path to the HTML, not the HTML itself
  fetched_at        TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS sections (
  accession         TEXT NOT NULL REFERENCES filings(accession),
  item              TEXT NOT NULL,
  title             TEXT NOT NULL,
  paragraphs        TEXT NOT NULL,   -- JSON list of strings
  word_count        INTEGER NOT NULL,
  refers_elsewhere  INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (accession, item)
);