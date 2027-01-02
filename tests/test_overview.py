import pytest
from briefing.parsing.sections import Section
from briefing.summarize.models import Citation, Overview, Point, SectionSummary
from briefing.summarize.postprocess import check_numbers, to_overview


def sec(item, paragraphs):
    return Section(item=item, title="t", paragraphs=paragraphs, word_count=1)


@pytest.fixture
def sections():
    return {
        "1A": sec(
            "1A",
            [
                "Two customers were 22% and 14% of revenue.",
                "Export controls cost $4.5 billion.",
            ],
        ),
        "7": sec(
            "7", ["Revenue rose 65% to $215.9 billion.", "Gross margin was 71.1%."]
        ),
    }


@pytest.fixture
def summaries():
    def point(item, p):
        return Point(claim="x", citations=[Citation(item=item, paragraph=p)])

    return [
        SectionSummary(item="1A", points=[point("1A", 1), point("1A", 2)]),
        SectionSummary(item="7", points=[point("7", 1), point("7", 2)]),
    ]


def overview(*points):
    return Overview(
        points=[
            Point(claim=c, citations=[Citation(item=i, paragraph=p) for i, p in cites])
            for c, cites in points
        ]
    )


def test_valid_overview_kept(sections, summaries):
    o = overview(
        ("Revenue rose 65%.", [("7", 1)]),
        ("Export charge of $4.5 billion.", [("1A", 2)]),
        ("Two big customers.", [("1A", 1), ("7", 2)]),
    )
    result, warnings = to_overview(o, summaries, sections)
    assert result == o
    assert warnings == []


def test_uncited_paragraph_dropped(sections, summaries):
    o = overview(
        ("Revenue rose 65%.", [("7", 1), ("7", 9)]),
        ("a", [("1A", 1)]),
        ("b", [("1A", 2)]),
    )
    result, warnings = to_overview(o, summaries, sections)
    assert result.points[0].citations == [Citation(item="7", paragraph=1)]
    assert warnings == ["overview: 7 [P9] not cited by any section summary"]


def test_point_without_allowed_citations_dropped(sections, summaries):
    o = overview(("Made up.", [("3", 1)]), ("a", [("1A", 1)]), ("b", [("1A", 2)]))
    result, warnings = to_overview(o, summaries, sections)
    assert len(result.points) == 2
    assert any("no valid citations" in w for w in warnings)
    assert "overview: only 2 of 3 points kept" in warnings


def test_figure_checked_against_filing(sections, summaries):
    o = overview(
        ("Revenue rose 70%.", [("7", 1)]), ("a", [("1A", 1)]), ("b", [("1A", 2)])
    )
    _, warnings = to_overview(o, summaries, sections)
    assert warnings == ["overview: 70 cannot be found in citations: Revenue rose 70%."]


def test_figures_across_sections(sections, summaries):
    o = overview(
        ("22% customer and 71.1% margin.", [("1A", 1), ("7", 2)]),
        ("a", [("1A", 1)]),
        ("b", [("1A", 2)]),
    )
    _, warnings = to_overview(o, summaries, sections)
    assert warnings == []


def test_duplicate_citations_kept_once(sections, summaries):
    o = overview(("a", [("7", 1), ("7", 1)]), ("b", [("1A", 1)]), ("c", [("1A", 2)]))
    result, _ = to_overview(o, summaries, sections)
    assert result.points[0].citations == [Citation(item="7", paragraph=1)]


def test_check_numbers_no_figures():
    assert check_numbers("7", "No numbers.", ["anything"]) == []
