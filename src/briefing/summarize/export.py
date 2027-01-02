import os
import re
from pathlib import Path

from briefing.summarize.models import Citation, Point, Report

# Briefing field, source Item (None for the overview), heading
SECTIONS: tuple[tuple[str, str | None, str], ...] = (
    ("overview", None, "Overview"),
    ("business", "1", "Business"),
    ("risks", "1A", "Risk factors"),
    ("legal", "3", "Legal proceedings"),
    ("results", "7", "Results and liquidity"),
    ("market_risk", "7A", "Market risk"),
)

DISCLAIMER = (
    "Generated from the company's public SEC filing. Every point cites the 10-K "
    "paragraphs it is based on. This is a research aid, not investment advice."
)


def _format_citations(citations: list[Citation]) -> str:
    # Group paragraph numbers by Item, keeping the order they first appear
    by_item: dict[str, list[int]] = {}
    for c in citations:
        by_item.setdefault(c.item, []).append(c.paragraph)
    parts = [
        f"Item {item} ¶{', ¶'.join(str(p) for p in paragraphs)}"
        for item, paragraphs in by_item.items()
    ]
    return "; ".join(parts)


def _format_point(point: Point) -> str:
    return f"- {point.claim} *({_format_citations(point.citations)})*"


def _empty_note(key: str, item: str | None, skipped: dict[str, str]) -> str:
    # Explain why a field is empty, so a gap isn't read as "nothing to report"
    reason = skipped.get(item if item else "Overview")
    if reason == "refers_elsewhere":
        return f"*Item {item} refers to another part of the filing, usually the notes to the financial statements; not yet summarized.*"
    if reason == "missing":
        return f"*Item {item} was not found in this filing.*"
    if reason:
        return "*Summary unavailable for this run; rerun to retry.*"
    if key == "overview":
        return "*No overview was generated.*"
    return "*No material items reported.*"


def to_markdown(report: Report, run: dict[str, str] | None = None) -> str:
    """Render a Report as a Markdown briefing.

    run: optional settings to show under the title, e.g.
    {"method": "map-reduce", "model": "...", "effort": "low", "prompt_version": "v1"}
    """
    lines = [
        f"# {report.company} ({report.ticker}): fiscal {report.fiscal_year} 10-K briefing",
        "",
        f"Filed {report.filed_date:%B} {report.filed_date.day}, {report.filed_date.year} · "
        f"Accession {report.accession}",
    ]
    if run:
        lines.append(" · ".join(f"{k.replace('_', ' ')}: {v}" for k, v in run.items()))
    lines += ["", f"> {DISCLAIMER}", ""]

    for key, item, heading in SECTIONS:
        title = heading if item is None else f"{heading} (Item {item})"
        lines += [f"## {title}", ""]
        points: list[Point] = getattr(report.briefing, key)
        if points:
            lines += [_format_point(p) for p in points]
        else:
            lines.append(_empty_note(key, item, report.skipped))
        lines.append("")

    lines += ["## Checks", ""]
    if report.warnings:
        lines += [f"- {w}" for w in report.warnings]
    else:
        lines.append(
            "No warnings: every citation exists and every figure appears in its cited paragraphs."
        )
    lines.append("")

    return "\n".join(lines)


def briefing_filename(
    report: Report, method: str, model: str, effort: str, prompt_version: str
) -> str:
    # e.g. NVDA-FY2026-map-reduce-gemini-4-hydrogen-low-v1.md
    model_name = model.split(":")[-1]
    parts = [
        report.ticker,
        f"FY{report.fiscal_year}",
        method,
        model_name,
        effort,
        prompt_version,
    ]
    return re.sub(r"[^A-Za-z0-9._-]+", "-", "-".join(parts)) + ".md"


def write_markdown(markdown: str, path: Path) -> None:
    # Write to a temporary file first, then replace, so a crash never leaves half a briefing
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(markdown, encoding="utf-8")
    os.replace(tmp, path)
