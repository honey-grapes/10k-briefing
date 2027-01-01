import pytest

from briefing.parsing.sections import Section
from briefing.summarize.models import Citation, MapPoint, MapSummary
from briefing.summarize.postprocess import extract_figures, to_section_summary


# A small Item 1A with three paragraphs, cited as [P1] to [P3]
@pytest.fixture
def section() -> Section:
    paragraphs = [
        "Revenue grew 37% to $4.2 billion in fiscal 2026.",
        "Two customers accounted for 1,200 units of backlog.",
        "We depend on a single foundry for manufacturing.",
    ]
    return Section(
        item="1A",
        title="Risk Factors",
        paragraphs=paragraphs,
        word_count=sum(len(p.split()) for p in paragraphs),
    )


def summarize(section: Section, *points: tuple[str, list[int]]):
    map_summary = MapSummary(
        points=[MapPoint(claim=c, paragraphs=p) for c, p in points]
    )
    return to_section_summary(map_summary, section)


# extract_figures
@pytest.mark.parametrize(
    "a, b",
    [
        ("$4.2 billion", "4.2 billion"),
        ("37%", "37 %"),
        ("1,200", "1200"),
        ("(1,234)", "1,234"),
        ("USD 5 million", "$5 million"),
    ],
)
def test_same_figure_in_different_formats(a, b):
    assert extract_figures(a) == extract_figures(b)


@pytest.mark.parametrize(
    "text, expected",
    [
        ("Revenue grew 37% to $4.2 billion.", {"37", "4.2"}),
        ("See Item 7A and Item 1 of this 10-K.", set()),
        ("Also discussed in the 10-Q and an 8-K.", set()),
        ("a million customers", set()),
        ("No numbers here.", set()),
        ("fiscal 2025-2026", set()),
        ("in fiscal year 2026", set()),
        ("FY2026 revenue", set()),
        (
            "2025-2026",
            {"2025", "2026"},
        ),  # a bare range with no "fiscal" is still checked
    ],
)
def test_extract_figures(text, expected):
    assert extract_figures(text) == expected


# to_section_summary
def test_valid_point_is_kept(section):
    summary, warnings = summarize(section, ("Revenue grew 37%.", [1]))
    assert summary.item == "1A"
    assert len(summary.points) == 1
    assert summary.points[0].citations == [Citation(item="1A", paragraph=1)]
    assert warnings == []


def test_out_of_range_citation_removed_point_kept(section):
    summary, warnings = summarize(section, ("Single foundry.", [3, 9]))
    assert summary.points[0].citations == [Citation(item="1A", paragraph=3)]
    assert len(warnings) == 1
    assert "[P9]" in warnings[0]


@pytest.mark.parametrize("bad", [[0], [4], [-1, 99]])
def test_point_without_valid_citations_is_dropped(section, bad):
    summary, warnings = summarize(section, ("Revenue grew 37%.", bad))
    assert summary.points == []
    assert any("no valid citations" in w for w in warnings)


def test_dropped_point_gets_no_figure_warnings(section):
    _, warnings = summarize(section, ("Revenue grew 37%.", [9]))
    assert not any("cannot be found" in w for w in warnings)


def test_missing_figure_warns_but_keeps_point(section):
    summary, warnings = summarize(section, ("Revenue grew 45%.", [1]))
    assert len(summary.points) == 1
    assert len(warnings) == 1
    assert "45" in warnings[0]


def test_figure_found_in_any_cited_paragraph(section):
    claim = "Revenue grew 37% and backlog reached 1,200 units."
    summary, warnings = summarize(section, (claim, [1, 2]))
    assert len(summary.points[0].citations) == 2
    assert warnings == []


def test_duplicate_paragraphs_become_one_citation(section):
    summary, _ = summarize(section, ("Single foundry.", [3, 3, 3]))
    assert summary.points[0].citations == [Citation(item="1A", paragraph=3)]


def test_citation_order_is_kept(section):
    summary, _ = summarize(section, ("Revenue and backlog.", [2, 1]))
    assert [c.paragraph for c in summary.points[0].citations] == [2, 1]


def test_item_references_are_not_checked_as_figures(section):
    _, warnings = summarize(section, ("Item 7A of the 10-K covers this.", [3]))
    assert warnings == []


def test_several_points_processed_independently(section):
    summary, warnings = summarize(
        section,
        ("Revenue grew 37%.", [1]),
        ("Made-up claim.", [42]),
        ("Single foundry.", [3]),
    )
    assert [p.claim for p in summary.points] == ["Revenue grew 37%.", "Single foundry."]
    assert len(warnings) == 2  # out of range + no valid citations
