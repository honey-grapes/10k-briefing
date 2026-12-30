# Check the "refers elsewhere" rule for sections that only point to another part of the filing
import pytest
from briefing.parsing.sections import parse_10k

LONG_TEXT = (
    "The company operates manufacturing and distribution facilities in many countries. "
    * 15
)


def make_10k(body: list[str]) -> str:
    """A minimal 10-K: Item 2 holds the paragraphs under test, between Items 1 and 3."""
    item = lambda num, title, paragraphs: f"<div>Item {num}. {title}</div>" + "".join(
        f"<div>{p}</div>" for p in paragraphs
    )
    return (
        "<html><body>"
        + item("1", "Business", [LONG_TEXT])
        + item("2", "Properties", body)
        + item("3", "Legal Proceedings", [LONG_TEXT])
        + "</body></html>"
    )


def refers(body: list[str]) -> bool:
    return (
        parse_10k(make_10k(body), accession="test", cik="0")
        .sections["2"]
        .refers_elsewhere
    )


@pytest.mark.parametrize(
    "body",
    [
        ["See Note 12 of the Notes to the Consolidated Financial Statements."],
        ["Not applicable."],
        [
            "The information required by this Item is set forth in our Consolidated Financial Statements."
        ],
        [
            "Information required by this Item is incorporated by reference from the Proxy Statement."
        ],
        [
            "Information required by Item 7A appears in Note 1 of the Notes to the Financial Statements."
        ],
        [
            "Ownership of Securities",
            "Information regarding ownership is incorporated by reference.",
        ],
    ],
    ids=[
        "see note",
        "not applicable",
        "set forth in",
        "incorporated by reference",
        "appears in",
        "subheading first",
    ],
)
def test_pointer_sections_are_flagged(body):
    assert refers(body)


@pytest.mark.parametrize(
    "body",
    [
        [LONG_TEXT + " For lease commitments, see Note 4."],
        ["See Note 12 for details.", LONG_TEXT, LONG_TEXT],
        [
            "Our headquarters is in Santa Clara, California, where we own and lease office space."
        ],
        ["None."],
    ],
    ids=[
        "long text mentioning a note",
        "pointer then real content",
        "short real content",
        "none",
    ],
)
def test_real_or_empty_sections_are_not_flagged(body):
    assert not refers(body)
