from briefing.parsing.sections import Section
from briefing.summarize.models import Citation, Point, SectionSummary
from briefing.summarize.postprocess import check_section_summary

SECTION = Section(
    item="7",
    title="MD&A",
    word_count=1,
    paragraphs=[
        "Revenue rose 65% to $215.9 billion in fiscal year 2026.",
        "Gross margin was 71.1%.",
    ],
)


def summary(*points, item="7"):
    return SectionSummary(
        item=item,
        points=[
            Point(claim=c, citations=[Citation(item=i, paragraph=p) for i, p in cites])
            for c, cites in points
        ],
    )


def test_clean_summary_has_no_warnings():
    s = summary(("Revenue rose 65% in fiscal year 2026.", [("7", 1)]))
    assert check_section_summary(s, SECTION) == []


def test_figure_not_in_cited_paragraph():
    s = summary(("Gross margin was 75.0%.", [("7", 2)]))
    assert check_section_summary(s, SECTION) == [
        "7: 75.0 cannot be found in citations: Gross margin was 75.0%."
    ]


def test_citation_beyond_reparsed_section():
    s = summary(("Margin was 71.1%.", [("7", 2), ("7", 9)]))
    w = check_section_summary(s, SECTION)
    assert w == ["7: 7 [P9] not in this section: Margin was 71.1%."]


def test_all_citations_invalid():
    s = summary(("x", [("7", 9)]))
    assert check_section_summary(s, SECTION)[-1] == "7: no valid citations: x"


def test_wrong_item():
    s = summary(("x", [("7", 1)]), item="1A")
    assert check_section_summary(s, SECTION)[0] == "7: summary is for Item 1A"


def test_long_claim():
    claim = " ".join(["word"] * 61)
    s = summary((claim, [("7", 1)]))
    assert check_section_summary(s, SECTION)[0].startswith("7: claim is over 60 words")
