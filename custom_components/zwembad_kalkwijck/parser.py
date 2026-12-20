"""Parser for the opening hours page of the municipality of Midden-Groningen."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from datetime import date
from html.parser import HTMLParser
import re

from .const import MINUTES_PER_DAY
from .models import Notice, NoticeItem, Pool, PoolData, Slot

DAYS = (
    "maandag",
    "dinsdag",
    "woensdag",
    "donderdag",
    "vrijdag",
    "zaterdag",
    "zondag",
)
_MONTHS = (
    "januari",
    "februari",
    "maart",
    "april",
    "mei",
    "juni",
    "juli",
    "augustus",
    "september",
    "oktober",
    "november",
    "december",
)
_VOID_TAGS = frozenset({"br", "hr", "img", "input", "link", "meta", "source", "wbr"})
_BLOCK_TAGS = frozenset({"br", "p", "li", "div", "h2", "h3", "h4", "td", "th"})

_TIME = r"(\d{1,2})[.:](\d{2})"
_SEP = r"\s*(?:[-–]|tot)\s*"
_RANGE_RE = re.compile(rf"{_TIME}{_SEP}{_TIME}")
_SLOT_RE = re.compile(rf"{_TIME}{_SEP}{_TIME}\s*(?:uur)?[\s.]*(?:\(([^)]*)\))?")
_FROM_RE = re.compile(rf"\bvanaf\s+{_TIME}")
_UNTIL_RE = re.compile(rf"\btot\s+{_TIME}")
_DATE_RE = re.compile(rf"\b(\d{{1,2}})\s+({'|'.join(_MONTHS)})(?:\s+(\d{{4}}))?\b")
_SENTENCE_RE = re.compile(r"(?<=[a-z)])\.\s+(?=[A-Z])")
CLOSED_RE = re.compile(r"\bgesloten\b")
_OPEN_RE = re.compile(r"\b(?:geopend|open)\b")
_PURPOSE_RE = re.compile(r"\bvoor\s+(.+)$")
_HEADER_PREFIX_RE = re.compile(r"^openingstijden\s+", re.IGNORECASE)
_REMARKS_HEADING = "goed om te weten"


class ParseError(Exception):
    """The page no longer has the layout this parser reads."""


class Node:
    """An element of the page with its children, enough to query a table."""

    __slots__ = ("attrs", "children", "parent", "tag")

    def __init__(self, tag: str, attrs: dict[str, str], parent: Node | None) -> None:
        self.tag = tag
        self.attrs = attrs
        self.parent = parent
        self.children: list[Node | str] = []

    def iter(self, tag: str | None = None) -> Iterator[Node]:
        """Yield descendants in document order, optionally one tag only."""
        for child in self.children:
            if isinstance(child, Node):
                if tag is None or child.tag == tag:
                    yield child
                yield from child.iter(tag)

    def has_class(self, name: str) -> bool:
        """Return whether the class attribute lists this name."""
        return name in self.attrs.get("class", "").split()

    def text(self) -> str:
        """Return the visible text with whitespace collapsed."""
        return " ".join("".join(self._text_parts()).split())

    def _text_parts(self) -> Iterator[str]:
        if self.tag in _BLOCK_TAGS:
            yield " "
        for child in self.children:
            if isinstance(child, Node):
                yield from child._text_parts()  # noqa: SLF001
            else:
                yield child


class _TreeBuilder(HTMLParser):
    """Build a Node tree from HTML, tolerant of unclosed tags."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = Node("root", {}, None)
        self._current = self.root

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        node = Node(tag, {key: value or "" for key, value in attrs}, self._current)
        self._current.children.append(node)
        if tag not in _VOID_TAGS:
            self._current = node

    def handle_endtag(self, tag: str) -> None:
        node: Node | None = self._current
        while node is not None and node.tag != tag:
            node = node.parent
        if node is not None and node.parent is not None:
            self._current = node.parent

    def handle_data(self, data: str) -> None:
        self._current.children.append(data.replace("\xa0", " "))


def parse_html(html: str) -> Node:
    """Return the root of the element tree of a page."""
    builder = _TreeBuilder()
    builder.feed(html)
    builder.close()
    return builder.root


def parse_page(html: str, today: date) -> PoolData:
    """Read pools, notice and remarks from the page; today anchors dates."""
    root = parse_html(html)
    return PoolData(
        pools=_parse_pools(root),
        notice=_parse_notice(root, today),
        remarks=_parse_remarks(root),
    )


def _minutes(hour: str, minute: str) -> int | None:
    """Return minutes after midnight, or None for an impossible time."""
    value = int(hour) * 60 + int(minute)
    return value if int(minute) < 60 and value <= MINUTES_PER_DAY else None


def parse_slots(text: str) -> list[Slot]:
    """Return every 'HH.MM - HH.MM uur (label)' period in a text."""
    slots: list[Slot] = []
    for match in _SLOT_RE.finditer(text):
        start = _minutes(match[1], match[2])
        end = _minutes(match[3], match[4])
        if start is None or end is None or end <= start:
            continue
        label = " ".join(match[5].split()) if match[5] else None
        slots.append(Slot(start, end, label or None))
    return slots


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def _parse_pools(root: Node) -> tuple[Pool, ...]:
    """Read the table whose first header is 'Dag'; one pool per other column."""
    for table in root.iter("table"):
        header_row = next((row for row in table.iter("tr") if any(row.iter("th"))), table)
        headers = [cell.text() for cell in header_row.iter("th")]
        if len(headers) < 2 or headers[0].lower() != "dag":
            continue
        names = [_HEADER_PREFIX_RE.sub("", header) for header in headers[1:]]
        weeks: list[list[list[Slot]]] = [[[] for _ in DAYS] for _ in names]
        for row in table.iter("tr"):
            cells = [child for child in row.children if isinstance(child, Node)]
            cells = [cell for cell in cells if cell.tag == "td"]
            if not cells or cells[0].text().lower() not in DAYS:
                continue
            weekday = DAYS.index(cells[0].text().lower())
            for column, cell in enumerate(cells[1 : len(names) + 1]):
                items = list(cell.iter("li")) or [cell]
                for item in items:
                    weeks[column][weekday].extend(parse_slots(item.text()))
        pools = tuple(
            Pool(
                key=slug(name),
                name=name[:1].upper() + name[1:],
                week=tuple(
                    tuple(sorted(day, key=lambda slot: (slot.start, slot.end)))
                    for day in week
                ),
            )
            for name, week in zip(names, weeks, strict=True)
            if slug(name)
        )
        if pools and any(day for pool in pools for day in pool.week):
            return pools
    raise ParseError("No opening hours table found")


def _parse_remarks(root: Node) -> tuple[str, ...]:
    """Return the list items under the 'Goed om te weten' heading."""
    for heading in root.iter("h3"):
        if heading.text().lower() != _REMARKS_HEADING or heading.parent is None:
            continue
        siblings = [
            child for child in heading.parent.children if isinstance(child, Node)
        ]
        for sibling in siblings[siblings.index(heading) + 1 :]:
            if sibling.tag == "ul":
                return tuple(text for item in sibling.iter("li") if (text := item.text()))
            break
    return ()


def _parse_notice(root: Node, today: date) -> Notice | None:
    """Return the banner above the page, or None when it is empty."""
    for banner in root.iter():
        if not banner.has_class("node__banner"):
            continue
        body = next((node for node in banner.iter() if node.has_class("text-long")), None)
        if body is None:
            continue
        title = next((node.text() for node in body.iter("h3")), None)
        items = tuple(
            replace(
                parse_notice_item(text, today),
                heading=next((bold.text() for bold in node.iter("strong")), None) or None,
            )
            for node in body.iter("li")
            if (text := node.text())
        )
        paragraphs = tuple(text for node in body.iter("p") if (text := node.text()))
        if title or items or paragraphs:
            return Notice(title or None, items, paragraphs)
    return None


def parse_day(text: str, today: date) -> date | None:
    """Return the date named in a text; without a year, the nearest one."""
    match = _DATE_RE.search(text.lower())
    if match is None:
        return None
    month = _MONTHS.index(match[2]) + 1
    years = [int(match[3])] if match[3] else [today.year - 1, today.year, today.year + 1]
    candidates: list[date] = []
    for year in years:
        try:
            candidates.append(date(year, month, int(match[1])))
        except ValueError:
            continue
    return min(candidates, key=lambda day: abs((day - today).days), default=None)


def parse_notice_item(text: str, today: date) -> NoticeItem:
    """Read date, closures and replacement opening hours from one notice line."""
    day = parse_day(text, today)
    closures: list[tuple[int, int]] = []
    openings: list[Slot] = []
    unprocessed: list[str] = []
    for sentence in _SENTENCE_RE.split(text):
        lowered = sentence.lower().rstrip(". ")
        times = _RANGE_RE.search(lowered)
        period = parse_slots(lowered)[:1] if times else []
        if CLOSED_RE.search(lowered) and day is not None:
            if period:
                closures.append((period[0].start, period[0].end))
            elif match := _FROM_RE.search(lowered):
                closures.append((_minutes(match[1], match[2]) or 0, MINUTES_PER_DAY))
            elif match := _UNTIL_RE.search(lowered):
                closures.append((0, _minutes(match[1], match[2]) or 0))
            else:
                closures.append((0, MINUTES_PER_DAY))
        elif _OPEN_RE.search(lowered) and day is not None and period:
            purpose = _PURPOSE_RE.search(lowered[times.end() :] if times else "")
            label = purpose[1].strip() if purpose else None
            openings.append(Slot(period[0].start, period[0].end, label))
        elif CLOSED_RE.search(lowered) or _OPEN_RE.search(lowered):
            unprocessed.append(sentence.strip())
    return NoticeItem(
        text=text,
        day=day,
        closures=tuple(closure for closure in closures if closure[1] > closure[0]),
        openings=tuple(openings),
        unprocessed=tuple(unprocessed),
    )
