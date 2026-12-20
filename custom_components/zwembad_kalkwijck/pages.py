"""Parsers for the activities, holiday programme, prices and overview pages."""

from __future__ import annotations

from datetime import date
import re
from urllib.parse import urldefrag, urljoin

from .const import BASE_URL, MAX_PROGRAMMES, MINUTES_PER_DAY
from .models import Activity, NoticeItem, Price, PriceCategory, Programme, Slot, SpecialEvent
from .parser import CLOSED_RE, DAYS, Node, ParseError, parse_day, parse_html, parse_slots, slug

_AMOUNT_RE = re.compile(r"€\s*(\d{1,3}(?:\.\d{3})*|\d+)(?:,(\d{2}))?")
_DAY_IN_TEXT_RE = re.compile("|".join(DAYS))
_HOLIDAY_WORDS = ("vakantie", "waterpret")


def _cells(row: Node) -> list[Node]:
    """Return the data cells of a table row."""
    return [child for child in row.children if isinstance(child, Node) and child.tag == "td"]


def _weekday(text: str) -> int | None:
    """Return the weekday a text starts with, such as 'Donderdag'."""
    lowered = text.lower().strip()
    return next((index for index, day in enumerate(DAYS) if lowered.startswith(day)), None)


def _ancestor(node: Node, class_name: str) -> Node | None:
    """Return the nearest ancestor that carries a class."""
    current = node.parent
    while current is not None and not current.has_class(class_name):
        current = current.parent
    return current


def parse_activities(html: str) -> tuple[Activity, ...]:
    """Read the weekly classes: one per collapsible item that has a timetable."""
    found: list[Activity] = []
    for item in parse_html(html).iter():
        if not item.has_class("pt--faq"):
            continue
        name = next((n.text() for n in item.iter() if n.has_class("faq__questiontext")), "")
        sessions = [session for table in item.iter("table") for session in _sessions(table)]
        if not name or not sessions:
            continue
        section = _ancestor(item, "pt--section")
        group = next((h.text() for h in section.iter("h2")), None) if section else None
        found.append(
            Activity(
                key=slug(name),
                name=name,
                group=group or None,
                description=next((p.text() for p in item.iter("p") if p.text()), None),
                sessions=tuple(sorted(sessions, key=lambda s: (s[0], s[1].start))),
            )
        )
    if not found:
        raise ParseError("No activity timetables found")
    return tuple(found)


def _sessions(table: Node) -> list[tuple[int, Slot]]:
    """Read (weekday, period) pairs; the day is in a cell or in the caption."""
    caption = next((node.text().lower() for node in table.iter("caption")), "")
    in_caption = _DAY_IN_TEXT_RE.search(caption)
    table_day = DAYS.index(in_caption[0]) if in_caption else None
    sessions: list[tuple[int, Slot]] = []
    for row in table.iter("tr"):
        cells = _cells(row)
        days = [day for cell in cells if (day := _weekday(cell.text())) is not None]
        weekday = days[0] if days else table_day
        if weekday is None:
            continue
        timed = [cell for cell in cells if parse_slots(cell.text())]
        plain = [
            text
            for cell in cells
            if cell not in timed and _weekday(text := cell.text()) is None and text
        ]
        for cell in timed:
            parts = list(cell.iter("li")) or list(cell.iter("p")) or [cell]
            for part in parts:
                for slot in parse_slots(part.text()):
                    label = slot.label or (plain[0] if plain else None)
                    sessions.append((weekday, Slot(slot.start, slot.end, label)))
    return sessions


def parse_programme(html: str, today: date, url: str) -> Programme | None:
    """Read a holiday programme: tables with a date, an activity and a time."""
    root = parse_html(html)
    events: list[SpecialEvent] = []
    closed: list[NoticeItem] = []
    for table in root.iter("table"):
        headers = [cell.text().lower() for cell in table.iter("th")]
        if "datum" not in headers or "tijd" not in headers:
            continue
        for row in table.iter("tr"):
            cells = _cells(row)
            if len(cells) < 3 or (day := parse_day(cells[0].text(), today)) is None:
                continue
            name = cells[1].text()
            periods = parse_slots(cells[2].text())
            for period in periods:
                events.append(SpecialEvent(day, name, period.start, period.end))
            if not periods and CLOSED_RE.search(name.lower()):
                closed.append(
                    NoticeItem(
                        text=f"{cells[0].text()} {name}",
                        day=day,
                        heading=cells[0].text(),
                        closures=((0, MINUTES_PER_DAY),),
                    )
                )
    if not events and not closed:
        return None
    notes = tuple(
        text
        for body in root.iter()
        if body.has_class("text-long")
        for item in body.iter("li")
        if (text := item.text())
    )
    title = next((node.text() for node in root.iter("h1")), "") or url
    return Programme(title, url, tuple(events), tuple(closed), notes)


def parse_programme_links(html: str) -> tuple[str, ...]:
    """Return the holiday pages the overview links to, on the municipality's site."""
    links: list[str] = []
    for anchor in parse_html(html).iter("a"):
        href = anchor.attrs.get("href", "")
        haystack = f"{href} {anchor.text()}".lower()
        if not href or not any(word in haystack for word in _HOLIDAY_WORDS):
            continue
        url = urldefrag(urljoin(f"{BASE_URL}/", href)).url
        if url.startswith(f"{BASE_URL}/") and url not in links:
            links.append(url)
    return tuple(links[:MAX_PROGRAMMES])


def parse_prices(html: str) -> tuple[PriceCategory, ...]:
    """Read every table that has rows ending in an amount in euros."""
    categories: list[PriceCategory] = []
    for table in parse_html(html).iter("table"):
        prices: list[Price] = []
        for row in table.iter("tr"):
            cells = _cells(row)
            if len(cells) < 2 or "€" not in (text := cells[-1].text()):
                continue
            amount = _AMOUNT_RE.search(text)
            value = (
                float(f"{amount[1].replace('.', '')}.{amount[2] or '00'}") if amount else None
            )
            prices.append(Price(cells[0].text(), text, value))
        if prices:
            caption = next((node.text() for node in table.iter("caption")), "")
            header = next((node.text() for node in table.iter("th")), "")
            categories.append(PriceCategory(caption or header, tuple(prices)))
    if not categories:
        raise ParseError("No price tables found")
    return tuple(categories)
