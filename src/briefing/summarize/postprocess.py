import re
from briefing.parsing.sections import Section
from briefing.summarize.models import MapSummary, SectionSummary, Point, Citation
from briefing.constants import NUMERIC_REGEX, NOT_FIGURES


# Normalize numeric format
def _core(match: str) -> str:
    return re.sub(r"[^\d.]", "", match).rstrip(".")


def extract_figures(text: str) -> set[str]:
    cleaned = NOT_FIGURES.sub(" ", text)
    return {core for m in NUMERIC_REGEX.findall(cleaned) if (core := _core(m))}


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
        claim_figures = extract_figures(claim)

        # Flag when the claim is too long
        if len(claim.split()) >= 60:
            warnings.append(f"{item}: claim is over 60 words: {claim}")

        # To check if some claimed figures have no support
        claim_supported = dict.fromkeys(claim_figures, 0)
        citations_to_add = []

        for p in paragraphs:
            # Flag when paragraph doesn't exist
            if p < 1 or p > max_p:
                warnings.append(f"{item}: [P{p}] out of range")
                continue

            citation = source[p - 1]
            citations_to_add.append(Citation(item=item, paragraph=p))
            # Flag figure mismatch
            citation_figures = extract_figures(citation)
            for figure in claim_figures:
                if figure in citation_figures:
                    claim_supported[figure] += 1

        if not citations_to_add:
            warnings.append(f"{item}: no valid citations: {claim} ")
            continue

        # Process unsupported figures
        for figure in [k for k, count in claim_supported.items() if count == 0]:
            warnings.append(f"{item}: {figure} cannot be found in citations: {claim}.")

        summary.points.append(Point(claim=claim, citations=citations_to_add))

    return summary, warnings
