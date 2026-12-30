"""Split a 10-K's HTML into Items.

Strategy:
1. Turn the HTML into an ordered list of text blocks (one per innermost block element).
2. Find where each Item starts:
   a. Preferred: follow the table of contents links (href="#id") to their targets.
   b. Fallback: short lines that look like "Item 1A. Risk Factors"; for each Item,
      keep the candidate followed by the most text (this skips the table of contents).
3. Each section runs from its heading to the next Item's heading.
"""

from __future__ import annotations

import re
import warnings
from bs4 import XMLParsedAsHTMLWarning
from dataclasses import dataclass, field

from bs4 import BeautifulSoup, Comment, NavigableString, Tag
from pydantic import BaseModel
from briefing.constants import REQUIRED_ITEMS

# --- Models ------------------------------------------------------------------


class Section(BaseModel):
    item: str  # "1A"
    title: str  # "Risk Factors"
    paragraphs: list[str]
    word_count: int
    refers_elsewhere: bool = False  # "See Item 7" / "Not applicable"


class ParsedFiling(BaseModel):
    accession: str
    cik: str
    form: str  # "10-K"
    sections: dict[str, Section]  # keyed by item; an item that isn't found is absent
    warnings: list[str]


# --- Constants ---------------------------------------------------------------

ITEMS = [
    "1",
    "1A",
    "1B",
    "1C",
    "1D",
    "2",
    "3",
    "4",
    "5",
    "6",
    "7",
    "7A",
    "8",
    "9",
    "9A",
    "9B",
    "9C",
    "10",
    "11",
    "12",
    "13",
    "14",
    "15",
    "16",
]
ITEM_ORDER = {item: i for i, item in enumerate(ITEMS)}

LONG_ITEMS = {"1A": 1000, "7": 1000}  # warn if shorter than this many words

DEFAULT_TITLES = {
    "1": "Business",
    "1A": "Risk Factors",
    "1B": "Unresolved Staff Comments",
    "1C": "Cybersecurity",
    "1D": "Information about Executive Officers",
    "2": "Properties",
    "3": "Legal Proceedings",
    "4": "Mine Safety Disclosures",
    "5": "Market for Registrant's Common Equity",
    "6": "Reserved",
    "7": "Management's Discussion and Analysis",
    "7A": "Quantitative and Qualitative Disclosures About Market Risk",
    "8": "Financial Statements and Supplementary Data",
    "9": "Changes in and Disagreements with Accountants",
    "9A": "Controls and Procedures",
    "9B": "Other Information",
    "9C": "Disclosure Regarding Foreign Jurisdictions that Prevent Inspections",
    "10": "Directors, Executive Officers and Corporate Governance",
    "11": "Executive Compensation",
    "12": "Security Ownership",
    "13": "Certain Relationships and Related Transactions",
    "14": "Principal Accountant Fees and Services",
    "15": "Exhibits and Financial Statement Schedules",
    "16": "Form 10-K Summary",
}

# Words a correct title should contain (a sanity check: mismatch -> warning, not failure).
TITLE_KEYWORDS = {
    "1": ["business"],
    "1A": ["risk"],
    "3": ["legal"],
    "7": ["discussion", "management"],
    "7A": ["market risk"],
    "9A": ["controls"],
}

BLOCK_TAGS = {
    "p",
    "div",
    "td",
    "th",
    "li",
    "tr",
    "table",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "body",
}

# "Item 1A.", "ITEM 7 -", "Item 9A:" ... The lookahead stops "Item 1Business" reading as 1B.
ITEM_RE = re.compile(
    r"^item\s*(\d{1,2}[a-d]?)(?![a-z0-9])\s*[.:\-\u2013\u2014]?\s*(.*)$", re.I
)
HEADING_MAX_CHARS = 150

POINTER_RE = re.compile(
    r"incorporated\s+(?:herein\s+)?by\s+reference|not\s+applicable|\bsee\s+(?:item|note)\b"
    r"|\brefer\s+to\s+(?:item|note)\b|set\s+forth\s+(?:in|under)|appears?\s+(?:in|under)"
    r"|(?:is|are)\s+(?:included|described|contained|presented)\s+(?:in|under)",
    re.I,
)
POINTER_MAX_WORDS = 150  # whole section at most this long...
POINTER_FIRST_PARAGRAPH_WORDS = 120  # ...and the pointer is in a short opening

PAGE_NUMBER_RE = re.compile(r"^(?:page\s*)?\d{1,3}$", re.I)
TOC_LINE_RE = re.compile(r"^table\s+of\s+contents$", re.I)
FOOTER_RE = re.compile(r"form\s+10-k", re.I)
PART_RE = re.compile(r"^part\s+(?:i{1,3}|iv)\b\.?$", re.I)


# --- Text blocks -------------------------------------------------------------


@dataclass
class Block:
    text: str
    in_table: bool
    ids: list[str] = field(default_factory=list)  # anchor ids that point at this block


def _normalize(text: str) -> str:
    text = (
        text.replace("\xa0", " ")
        .replace("\u200b", "")
        .replace("\u2019", "'")
        .replace("\u2018", "'")
        .replace("\u201c", '"')
        .replace("\u201d", '"')
    )
    return re.sub(r"\s+", " ", text).strip()


def _block_ancestor(node: NavigableString) -> Tag:
    parent = node.parent
    while parent is not None and parent.name not in BLOCK_TAGS:
        parent = parent.parent
    return parent


def _clean_soup(html: str) -> BeautifulSoup:
    warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)
    soup = BeautifulSoup(html, "lxml")
    for tag in soup.find_all(["script", "style", "ix:header"]):
        tag.decompose()
    for hidden in soup.find_all(
        style=lambda s: s and "display:none" in s.replace(" ", "").lower()
    ):
        hidden.decompose()
    return soup


def _linearize(soup: BeautifulSoup) -> list[Block]:
    """Ordered text blocks, one per innermost block element."""
    blocks: list[Block] = []
    root = soup.body or soup
    pending_ids: list[str] = []
    current: Tag | None = None
    parts: list[str] = []
    ids: list[str] = []
    in_table = False

    def flush() -> None:
        text = _normalize(" ".join(parts))
        if text:
            blocks.append(Block(text=text, in_table=in_table, ids=list(ids)))
        elif ids:
            # an anchor with no text of its own: hand its ids to the next block
            pending_ids.extend(ids)

    for node in root.descendants:
        if isinstance(node, Tag):
            for attr in ("id", "name"):
                value = node.get(attr)
                if value:
                    pending_ids.append(value)
            continue
        if isinstance(node, Comment) or not isinstance(node, NavigableString):
            continue
        if not node.strip():
            continue
        block = _block_ancestor(node)
        if block is not current:
            flush()
            current, parts, ids = block, [], []
            in_table = block is not None and (
                block.name in ("td", "th", "tr", "table")
                or block.find_parent("table") is not None
            )
        parts.append(str(node))
        if pending_ids:
            ids.extend(pending_ids)
            pending_ids.clear()
    flush()
    return blocks


# --- Finding section starts --------------------------------------------------


@dataclass
class Start:
    index: int  # block index of the heading
    item: str
    title: str
    body_from: int  # first block index of the section body


def _match_item(text: str) -> tuple[str, str] | None:
    m = ITEM_RE.match(text)
    if not m:
        return None
    item = m.group(1).upper()
    if item not in ITEM_ORDER:
        return None
    return item, m.group(2).strip()


def _title_and_body(
    blocks: list[Block], index: int, item: str, title: str
) -> tuple[str, int]:
    """Title for a heading at blocks[index]; if the heading line has none, use the next short block."""
    title = re.sub(r"\s*\d{1,3}$", "", title).strip()  # drop a trailing page number
    title = title.rstrip(" .:")
    body_from = index + 1
    if not title and body_from < len(blocks):
        nxt = blocks[body_from].text
        if len(nxt) <= HEADING_MAX_CHARS and not _match_item(nxt):
            title = nxt.rstrip(" .:")
            body_from += 1
    return title or DEFAULT_TITLES.get(item, ""), body_from


def _starts_from_toc_links(soup: BeautifulSoup, blocks: list[Block]) -> list[Start]:
    """Use the table of contents' internal links (href="#...") to locate each Item."""
    targets: dict[str, str] = {}
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if not href.startswith("#") or len(href) < 2:
            continue
        row = a.find_parent("tr")
        label = _normalize(row.get_text(" ") if row else a.get_text(" "))
        match = _match_item(label)
        if match and match[0] not in targets:
            targets[match[0]] = href[1:]

    id_to_block = {}
    for i, block in enumerate(blocks):
        for anchor_id in block.ids:
            id_to_block.setdefault(anchor_id, i)

    starts = []
    for item, target in targets.items():
        index = id_to_block.get(target)
        if index is None:
            continue
        # The target is often the heading itself; if not, look a few blocks ahead for it.
        for j in range(index, min(index + 4, len(blocks))):
            match = _match_item(blocks[j].text)
            if match and match[0] == item and len(blocks[j].text) <= HEADING_MAX_CHARS:
                title, body_from = _title_and_body(blocks, j, item, match[1])
                starts.append(Start(j, item, title, body_from))
                break
        else:
            starts.append(Start(index, item, DEFAULT_TITLES.get(item, ""), index))
    return starts


def _fill_missing(starts: list[Start], fallback: list[Start]) -> list[Start]:
    """Add heading-found Items the table of contents missed, if they sit in the right order."""
    found = {s.item for s in starts}
    merged = list(starts)
    for cand in sorted(fallback, key=lambda s: s.index):
        if cand.item in found:
            continue
        rank = ITEM_ORDER[cand.item]
        before = [s.index for s in merged if ITEM_ORDER[s.item] < rank]
        after = [s.index for s in merged if ITEM_ORDER[s.item] > rank]
        if (not before or cand.index > max(before)) and (
            not after or cand.index < min(after)
        ):
            merged.append(cand)
            found.add(cand.item)
    return merged


def _starts_from_headings(blocks: list[Block]) -> list[Start]:
    """Fallback: short "Item X" lines; per Item, keep the one followed by the most text."""
    candidates: list[Start] = []
    for i, block in enumerate(blocks):
        if len(block.text) > HEADING_MAX_CHARS:
            continue
        match = _match_item(block.text)
        if match:
            title, body_from = _title_and_body(blocks, i, *match)
            candidates.append(Start(i, match[0], title, body_from))

    word_counts = [len(b.text.split()) for b in blocks]
    best: dict[str, tuple[int, Start]] = {}
    for k, cand in enumerate(candidates):
        end = candidates[k + 1].index if k + 1 < len(candidates) else len(blocks)
        span = sum(word_counts[cand.body_from : end])
        if cand.item not in best or span > best[cand.item][0]:
            best[cand.item] = (span, cand)
    return [start for _, start in best.values()]


# --- Building sections -------------------------------------------------------


def _is_noise(text: str) -> bool:
    if PAGE_NUMBER_RE.match(text) or TOC_LINE_RE.match(text) or PART_RE.match(text):
        return True
    # page footers such as "NVIDIA Corporation | 2026 Form 10-K | 23"
    return (
        len(text) < 100
        and bool(FOOTER_RE.search(text))
        and bool(re.search(r"\d+\s*$", text))
    )


def _build_section(start: Start, blocks: list[Block], end: int) -> Section:
    paragraphs = [
        b.text
        for b in blocks[start.body_from : end]
        if not b.in_table and not _is_noise(b.text)
    ]
    words = sum(len(p.split()) for p in paragraphs)
    lead = " ".join(paragraphs[:2])  # first two paragraphs: a subheading may come first
    refers = (
        words <= POINTER_MAX_WORDS
        and len(lead.split()) <= POINTER_FIRST_PARAGRAPH_WORDS
        and bool(POINTER_RE.search(lead))
    )
    return Section(
        item=start.item,
        title=start.title,
        paragraphs=paragraphs,
        word_count=words,
        refers_elsewhere=refers,
    )


def _check(sections: dict[str, Section], order: list[str]) -> list[str]:
    warnings = []
    for item in REQUIRED_ITEMS:
        if item not in sections:
            warnings.append(f"Item {item} not found")
    for item, minimum in LONG_ITEMS.items():
        section = sections.get(item)
        if section and not section.refers_elsewhere and section.word_count < minimum:
            warnings.append(f"Item {item} has only {section.word_count} words")
    for item, keywords in TITLE_KEYWORDS.items():
        section = sections.get(item)
        if section and not any(k in section.title.lower() for k in keywords):
            warnings.append(f"Item {item} title looks wrong: {section.title!r}")
    ranks = [ITEM_ORDER[i] for i in order]
    if ranks != sorted(ranks):
        warnings.append(f"Items out of order: {order}")
    return warnings


# --- Public ------------------------------------------------------------------


def parse_10k(html: str, accession: str, cik: str, form: str = "10-K") -> ParsedFiling:
    soup = _clean_soup(html)
    blocks = _linearize(soup)

    from_headings = _starts_from_headings(blocks)
    starts = _starts_from_toc_links(soup, blocks)
    method = "toc links"
    if len({s.item for s in starts} & set(REQUIRED_ITEMS)) < 3:
        starts, method = from_headings, "headings"
    else:
        starts = _fill_missing(starts, from_headings)
    starts.sort(key=lambda s: s.index)

    sections: dict[str, Section] = {}
    for k, start in enumerate(starts):
        end = starts[k + 1].index if k + 1 < len(starts) else len(blocks)
        sections[start.item] = _build_section(start, blocks, end)

    warnings = _check(sections, [s.item for s in starts])
    if warnings:
        warnings.insert(0, f"Sections located by {method}")
    return ParsedFiling(
        accession=accession, cik=cik, form=form, sections=sections, warnings=warnings
    )
