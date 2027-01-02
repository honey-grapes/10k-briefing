import re
from briefing.parsing.sections import Section
from briefing.summarize.models import (
    MapSummary,
    SectionSummary,
    Point,
    Citation,
    Overview,
)
from briefing.constants import NUMERIC_REGEX, NOT_FIGURES, MAX_CLAIM_WORDS


# Normalize numeric format
def _core(match: str) -> str:
    return re.sub(r"[^\d.]", "", match).rstrip(".")


def extract_figures(text: str) -> set[str]:
    cleaned = NOT_FIGURES.sub(" ", text)
    return {core for m in NUMERIC_REGEX.findall(cleaned) if (core := _core(m))}


def check_numbers(label: str, claim: str, cited_texts: list[str]) -> list[str]:
    """Warn for each figure in the claim that none of the cited paragraphs contain."""
    claim_figures = extract_figures(claim)
    if not claim_figures:
        return []
    cited_figures = set().union(*(extract_figures(t) for t in cited_texts))
    return [
        f"{label}: {figure} cannot be found in citations: {claim}"
        for figure in sorted(claim_figures - cited_figures)
    ]


# Rerun the checks on a saved section summary, e.g. one loaded from the cache
def check_section_summary(summary: SectionSummary, section: Section) -> list[str]:
    item = section.item
    source = section.paragraphs
    warnings: list[str] = []

    if summary.item != item:
        warnings.append(f"{item}: summary is for Item {summary.item}")

    for point in summary.points:
        claim = point.claim
        if len(claim.split()) > MAX_CLAIM_WORDS:
            warnings.append(f"{item}: claim is over {MAX_CLAIM_WORDS} words: {claim}")

        # Citations were valid when saved; this catches a section re-parsed since then
        cited_texts: list[str] = []
        for c in point.citations:
            if c.item != item or c.paragraph < 1 or c.paragraph > len(source):
                warnings.append(
                    f"{item}: {c.item} [P{c.paragraph}] not in this section: {claim}"
                )
                continue
            cited_texts.append(source[c.paragraph - 1])

        if not cited_texts:
            warnings.append(f"{item}: no valid citations: {claim}")
            continue

        warnings.extend(check_numbers(item, claim, cited_texts))

    return warnings


# Check and convert the map output into section summary
def to_section_summary(
    map_summary: MapSummary, section: Section
) -> tuple[SectionSummary, list[str]]:
    item = section.item
    source = section.paragraphs
    max_p = len(source)
    warnings: list[str] = []
    summary = SectionSummary(item=item, points=[])

    # Add the points into section summary
    # If there's at least 1 valid citation then keep the point
    # Each point requires 1 citation per model
    for map_point in map_summary.points:
        claim, paragraphs = map_point.claim, map_point.paragraphs
        paragraphs = list(dict.fromkeys(paragraphs))

        # Flag when the claim is too long
        if len(claim.split()) >= MAX_CLAIM_WORDS:
            warnings.append(f"{item}: claim is over 60 words: {claim}")

        # To check if some claimed figures have no support
        citations_to_add = []
        cited_texts = []

        for p in paragraphs:
            # Flag when paragraph doesn't exist
            if p < 1 or p > max_p:
                warnings.append(f"{item}: [P{p}] out of range")
                continue

            citation = source[p - 1]
            citations_to_add.append(Citation(item=item, paragraph=p))
            cited_texts.append(citation)

        if not citations_to_add:
            warnings.append(f"{item}: no valid citations: {claim} ")
            continue

        # Process unsupported figures
        warnings.extend(check_numbers(item, claim, cited_texts))
        summary.points.append(Point(claim=claim, citations=citations_to_add))

    return summary, warnings


# Check the overview's citations against the section summaries, and its figures against the filing
def to_overview(
    overview: Overview,
    section_summaries: list[SectionSummary],
    sections: dict[str, Section],
) -> tuple[Overview, list[str]]:
    label = "overview"
    warnings: list[str] = []
    allowed = {
        (c.item, c.paragraph)
        for s in section_summaries
        for p in s.points
        for c in p.citations
    }
    points: list[Point] = []

    for point in overview.points:
        # Keep each citation once, in order, if a section summary cited it
        citations: list[Citation] = []
        for c in dict.fromkeys((c.item, c.paragraph) for c in point.citations):
            if c not in allowed:
                warnings.append(
                    f"{label}: {c[0]} [P{c[1]}] not cited by any section summary"
                )
                continue
            citations.append(Citation(item=c[0], paragraph=c[1]))

        if not citations:
            warnings.append(f"{label}: no valid citations: {point.claim}")
            continue

        # Allowed citations come from the map step, so their sections and paragraphs exist
        cited_texts = [sections[c.item].paragraphs[c.paragraph - 1] for c in citations]
        warnings.extend(check_numbers(label, point.claim, cited_texts))
        points.append(Point(claim=point.claim, citations=citations))

    if len(points) < 3:
        warnings.append(f"{label}: only {len(points)} of 3 points kept")

    return Overview(points=points), warnings
