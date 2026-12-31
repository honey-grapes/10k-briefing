# Check necessary properties
import pytest
from briefing.constants import REQUIRED_ITEMS
from briefing.parsing.sections import _match_item


def test_required_items_found(parsed):
    filing = parsed["filing"]
    assert set(REQUIRED_ITEMS) <= filing.sections.keys()


def test_no_warnings(parsed):
    filing = parsed["filing"]
    assert filing.warnings == []


def test_sections_length(parsed):
    filing = parsed["filing"]
    for item in ("1A", "7"):
        assert filing.sections[item].word_count > 3000, item


def test_matches_expected(parsed, expected):
    filing = parsed["filing"]
    assert filing.sections.keys() == expected["sections"].keys()
    for item, exp in expected["sections"].items():
        cur = filing.sections[item]
        assert cur.title == exp["title"], item
        assert cur.refers_elsewhere == exp["refers_elsewhere"], item
        assert cur.word_count == exp["word_count"], item


@pytest.mark.parametrize(
    "text, item",
    [
        ("Item 1A. Risk Factors", "1A"),
        ("ITEM 7 – Management's Discussion", "7"),
        ("Item\xa09A: Controls", "9A"),
        ("Item 1Business", None),
    ],
)
def test_match_item(text, item):
    result = _match_item(text)
    assert (result[0] if result else None) == item
