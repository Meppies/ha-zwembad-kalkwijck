"""The parser against the captured page and against awkward input."""

from datetime import date

import pytest

from custom_components.zwembad_kalkwijck.models import Slot
from custom_components.zwembad_kalkwijck.parser import (
    ParseError,
    parse_notice_item,
    parse_page,
)

TODAY = date(2026, 12, 20)


def test_pools_and_week(page_html: str) -> None:
    """Both pools are read with every period of the week."""
    data = parse_page(page_html, TODAY)
    assert [(pool.key, pool.name) for pool in data.pools] == [
        ("wedstrijdbad_buitenbad", "Wedstrijdbad/buitenbad"),
        ("warmwaterbad", "Warmwaterbad"),
    ]
    main, warm = data.pools
    assert main.week[0] == (Slot(420, 795), Slot(825, 885), Slot(1140, 1215))
    assert main.week[1][-1] == Slot(810, 885, "1/2 bad")
    assert main.week[2][-1] == Slot(1155, 1230, "banenzwemmen")
    assert main.week[4][-1] == Slot(1230, 1260, "vrouwenzwemmen")
    assert main.week[5] == (
        Slot(540, 600, "banenzwemmen"),
        Slot(600, 660, "oefenuur lessers"),
        Slot(600, 990),
    )
    assert warm.week[6] == (Slot(600, 990),)
    assert sum(len(day) for pool in data.pools for day in pool.week) == 31
    assert data.pool("warmwaterbad") is warm
    assert data.pool("missing") is None


def test_notice_and_remarks(page_html: str) -> None:
    """The December banner yields two dated closures and one paragraph."""
    data = parse_page(page_html, TODAY)
    notice = data.notice
    assert notice is not None
    assert notice.title == "Aangepaste openingstijden en zwemactiviteiten in december"
    first, second = notice.items
    assert first.day == date(2026, 12, 17)
    assert first.heading == "Donderdag 17 december"
    assert first.closures == ((930, 1080),)
    assert first.unprocessed == ("Geopend vanaf 18.45 uur voor aquasporten.",)
    assert first.applied
    assert second.day == date(2026, 12, 18)
    assert second.closures == ((870, 1080),)
    assert len(notice.paragraphs) == 1
    assert notice.paragraphs[0].endswith("op onze contactpagina.")
    assert data.remarks == (
        "Na het banenzwemmen verandert de diepte van het warmwaterbad naar 75 cm.",
        "Tijdens het diplomazwemmen is het zwembad gesloten van 10.00 - 14.30 uur.",
    )


@pytest.mark.parametrize(
    ("text", "today", "expected"),
    [
        ("Vrijdag 1 januari gesloten.", date(2026, 12, 20), date(2027, 1, 1)),
        ("Donderdag 31 december gesloten.", date(2027, 1, 2), date(2026, 12, 31)),
        ("Zaterdag 5 juni 2027 gesloten.", date(2026, 12, 20), date(2027, 6, 5)),
        ("Op 30 februari gesloten.", date(2026, 12, 20), None),
        ("Tijdens de vakantie gesloten.", date(2026, 12, 20), None),
    ],
)
def test_notice_dates(text: str, today: date, expected: date | None) -> None:
    """A date without a year becomes the nearest such date."""
    assert parse_notice_item(text, today).day == expected


def test_notice_closure_forms() -> None:
    """Whole day, from a time, until a time and a range are all understood."""
    assert parse_notice_item("Vrijdag 25 december gesloten.", TODAY).closures == ((0, 1440),)
    assert parse_notice_item("Donderdag 24 december gesloten vanaf 16.00 uur.", TODAY).closures == (
        (960, 1440),
    )
    assert parse_notice_item("Zaterdag 2 januari gesloten tot 12.00 uur.", TODAY).closures == (
        (0, 720),
    )
    assert parse_notice_item("Maandag 28 december gesloten van 9.00 - 11.30 uur.", TODAY).closures == (
        (540, 690),
    )


def test_notice_opening_and_unprocessed() -> None:
    """A dated opening with both times replaces the day; the rest is only shown."""
    item = parse_notice_item(
        "Donderdag 31 december Geopend van 08.00 - 12.00 uur voor banenzwemmen. Gezellig!", TODAY
    )
    assert item.openings == (Slot(480, 720, "banenzwemmen"),)
    assert item.applied
    plain = parse_notice_item("Zondag 27 december open van 10.00 - 14.00 uur.", TODAY)
    assert plain.openings == (Slot(600, 840, None),)

    undated = parse_notice_item("Het zwembad is gesloten tijdens het diplomazwemmen.", TODAY)
    assert undated.day is None
    assert not undated.applied
    assert undated.unprocessed == ("Het zwembad is gesloten tijdens het diplomazwemmen.",)
    assert parse_notice_item("Neem een handdoek mee.", TODAY).unprocessed == ()


def test_missing_table() -> None:
    """A page without the table is a ParseError, not an empty schedule."""
    with pytest.raises(ParseError):
        parse_page("<html><body><p>Onderhoud</p></body></html>", TODAY)
    empty = "<table><tr><th>Dag</th><th>Openingstijden bad</th></tr><tr><td>Maandag</td><td>-</td></tr></table>"
    with pytest.raises(ParseError):
        parse_page(empty, TODAY)
    other = "<table><tr><th>Naam</th><th>Prijs</th></tr><tr><td>Kaartje</td><td>5</td></tr></table>"
    with pytest.raises(ParseError):
        parse_page(other, TODAY)


def test_tolerant_input() -> None:
    """Cells without lists, impossible times, unknown rows and stray tags."""
    html = """
    <section class="node__banner"><div class="text-long"></div></section>
    <section class="node__banner"><p>geen tekstblok</p></section>
    <h3>Goed om te weten</h3><p>geen lijst</p>
    <table><thead><tr><th>Dag</th><th>Openingstijden peuterbad</th><th>Openingstijden !!!</th></tr></thead>
    <tr><td>Maandag</td><td>07:00 – 09:00 uur en 25.00 - 26.00 uur, 10.75 - 11.00 uur, 12.00 - 11.00 uur
      <br></span></td><td>08.00 - 09.00</td></tr>
    <tr><td>Feestdagen</td><td>10.00 - 12.00 uur</td></tr>
    <tr><th>kop</th></tr></table></div></nonsense>
    """
    data = parse_page(html, TODAY)
    assert [pool.key for pool in data.pools] == ["peuterbad"]
    assert data.pools[0].week[0] == (Slot(420, 540),)
    assert data.pools[0].week[1] == ()
    assert data.notice is None
    assert data.remarks == ()
