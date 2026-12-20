"""The activities, holiday, prices and overview parsers on the captured pages."""

from datetime import date, datetime

import pytest

from custom_components.zwembad_kalkwijck.const import POOL_TZ
from custom_components.zwembad_kalkwijck.models import PoolData, Slot, SpecialEvent
from custom_components.zwembad_kalkwijck.pages import (
    parse_activities,
    parse_prices,
    parse_programme,
    parse_programme_links,
)
from custom_components.zwembad_kalkwijck.parser import ParseError, parse_page
from custom_components.zwembad_kalkwijck.schedule import (
    activity_state,
    next_change,
    schedule_payload,
    session_events,
    sessions_for,
    slots_for,
)

from .conftest import HOLIDAY_URL, fixture

TODAY = date(2026, 12, 20)


@pytest.fixture
def data(page_html: str) -> PoolData:
    """Return everything the integration reads, as of 20 December 2026."""
    base = parse_page(page_html, TODAY)
    programme = parse_programme(fixture("holiday.html"), TODAY, HOLIDAY_URL)
    assert programme is not None
    return PoolData(
        base.pools,
        base.notice,
        base.remarks,
        activities=parse_activities(fixture("activities.html")),
        programmes=(programme,),
        prices=parse_prices(fixture("prices.html")),
    )


def local(month: int, day: int, hour: int, minute: int = 0) -> datetime:
    """Return a moment around the 2026 Christmas holiday in the pool's zone."""
    return datetime(2026 if month == 12 else 2027, month, day, hour, minute, tzinfo=POOL_TZ)


def test_activities() -> None:
    """Seven classes are read, whatever shape their timetable has."""
    activities = {a.key: a for a in parse_activities(fixture("activities.html"))}
    assert list(activities) == [
        "aquarobics",
        "aquajogging",
        "trimzwemmen",
        "aquadrums",
        "aquabike_compleet",
        "baby_en_peuterzwemmen",
        "peutersurvival",
    ]
    robics = activities["aquarobics"]
    assert robics.group == "Aquasport"
    assert robics.description is not None
    assert robics.description.startswith("Oefeningen op muziek")
    assert robics.sessions == (
        (0, Slot(555, 585)),
        (0, Slot(840, 870)),
        (0, Slot(1140, 1170)),
        (0, Slot(1170, 1200)),
        (3, Slot(870, 900)),
    )
    assert activities["trimzwemmen"].sessions == ((3, Slot(1210, 1240)),)
    assert activities["aquadrums"].sessions == ((3, Slot(1140, 1185)),)
    assert activities["aquabike_compleet"].sessions == (
        (0, Slot(510, 540)),
        (4, Slot(540, 570)),
        (4, Slot(585, 615)),
    )
    baby = activities["baby_en_peuterzwemmen"]
    assert baby.group == "Baby's en peuters"
    assert baby.sessions == (
        (2, Slot(590, 620, "Kinderen van 2 tot 4 jaar")),
        (2, Slot(625, 655, "Kinderen van 1 tot 2 jaar")),
        (2, Slot(660, 690, "Kinderen vanaf 3 maanden tot 1 jaar")),
    )
    assert activities["peutersurvival"].sessions == (
        (2, Slot(540, 585)),
        (4, Slot(590, 635)),
        (4, Slot(640, 685, "beginnersgroep")),
    )
    with pytest.raises(ParseError):
        parse_activities("<div class='pt--faq'><span class='faq__questiontext'>Regels</span></div>")


def test_programme() -> None:
    """The Christmas programme gives 15 activities, 3 closing days and 4 notes."""
    programme = parse_programme(fixture("holiday.html"), TODAY, HOLIDAY_URL)
    assert programme is not None
    assert programme.title == "Waterpret in de kerstvakantie 2026/2027"
    assert len(programme.events) == 15
    assert programme.events[0] == SpecialEvent(
        date(2026, 12, 19), "Kinderloopmat en stormbaan", 600, 960
    )
    assert programme.events[-1].day == date(2027, 1, 3)
    new_year = next(e for e in programme.events if e.day == date(2027, 1, 1))
    assert new_year.name.startswith("Nieuwjaarsduik")
    assert (new_year.start, new_year.end) == (600, 720)
    assert [(item.day, item.heading, item.closures) for item in programme.closed] == [
        (date(2026, 12, 25), "Vr 25 december", ((0, 1440),)),
        (date(2026, 12, 26), "Za 26 december", ((0, 1440),)),
        (date(2026, 12, 31), "Do 31 december", ((0, 1440),)),
    ]
    assert programme.closed[0].text == "Vr 25 december Gesloten – 1e kerstdag"
    assert len(programme.notes) == 4
    assert programme.notes[0].startswith("Voor alle activiteiten heb je minimaal zwemdiploma A")
    assert parse_programme("<table><tr><th>Datum</th><th>Tijd</th></tr></table>", TODAY, "u") is None
    other = "<table><tr><th>Naam</th></tr><tr><td>1 mei</td><td>x</td><td>10.00 - 11.00</td></tr></table>"
    assert parse_programme(other, TODAY, "u") is None
    untitled = (
        "<table><tr><th>Datum</th><th>Activiteit</th><th>Tijd</th></tr>"
        "<tr><td>geen datum</td><td>x</td><td>10.00 - 11.00</td></tr>"
        "<tr><td>Ma 4 januari</td><td>Disco</td><td>10.00 - 11.00 uur</td></tr></table>"
    )
    parsed = parse_programme(untitled, TODAY, "https://example.invalid/p")
    assert parsed is not None
    assert parsed.title == "https://example.invalid/p"
    assert parsed.events == (SpecialEvent(date(2027, 1, 4), "Disco", 600, 660),)


def test_programme_links() -> None:
    """Only holiday pages on the municipality's own site are followed."""
    assert parse_programme_links(fixture("overview.html")) == (HOLIDAY_URL,)
    html = (
        '<a href="/zomervakantie-in-het-zwembad#week-1">Zomer</a>'
        '<a href="/zomervakantie-in-het-zwembad">Zomer</a>'
        '<a href="https://elders.example/vakantie">Elders</a>'
        '<a href="/contact">Contact</a><a>Vakantie zonder link</a>'
        '<a href="/a">Waterpret</a><a href="/b">Waterpret</a><a href="/c">Waterpret</a>'
    )
    assert parse_programme_links(html) == (
        "https://www.midden-groningen.nl/zomervakantie-in-het-zwembad",
        "https://www.midden-groningen.nl/a",
        "https://www.midden-groningen.nl/b",
    )


def test_prices() -> None:
    """Five price tables are read with their amounts in euros."""
    categories = parse_prices(fixture("prices.html"))
    assert [(c.name, len(c.prices)) for c in categories] == [
        ("Prijzen recreatief zwemmen 2026", 11),
        ("Prijzen zwemlessen", 12),
        ("Prijzen baby-peuterzwemmen", 4),
        ("Prijzen aquasporten", 5),
        ("Overige prijzen", 2),
    ]
    swim = {price.name: price.amount for price in categories[0].prices}
    assert swim["Losse baden vanaf 3 jaar"] == 4.0
    assert swim["Gezinsjaarabonnement"] == 383.7
    lessons = {price.name: price for price in categories[1].prices}
    assert lessons["Zwempas (1 keer nodig)"].amount == 7.0
    assert lessons["Zwemles (4 keer 45 minuten)"].amount == 24.1
    assert lessons["Zwempakket ABC"].amount == 700.0
    party = categories[4].prices[1]
    assert party.text == "vanaf € 11,50 per persoon"
    assert party.amount == 11.5
    assert parse_prices(
        "<table><tr><th>Soort</th></tr><tr><td>Groot</td><td>€ 1.250,00</td></tr>"
        "<tr><td>Onbekend</td><td>€ op aanvraag</td></tr></table>"
    )[0].prices[0].amount == 1250.0
    with pytest.raises(ParseError):
        parse_prices("<table><tr><td>Niets</td><td>gratis</td></tr></table>")


def test_holiday_closes_the_pools(data: PoolData) -> None:
    """Christmas Day has no periods and no classes; the day before is normal."""
    main = data.pools[0]
    assert slots_for(main, data.adjustments, date(2026, 12, 25)) == ()
    assert slots_for(main, data.adjustments, date(2026, 12, 24)) == main.week[3]
    assert sessions_for(data, date(2026, 12, 25)) == ()
    assert [s.name for s in sessions_for(data, date(2026, 12, 18))][:2] == [
        "Aquabike compleet",
        "Aquabike compleet",
    ]


def test_sessions_and_activity_state(data: PoolData) -> None:
    """Classes and holiday activities are merged per day and followed in time."""
    monday = sessions_for(data, date(2026, 12, 21))
    assert [(s.start, s.name, s.special) for s in monday] == [
        (510, "Aquabike compleet", False),
        (555, "Aquarobics", False),
        (795, "Aquajogging", False),
        (840, "Aquarobics", False),
        (
            840,
            "Kinderloopmat en voorronde kampioenschap bommetje "
            "(aanmelden verplicht – vraag bij de receptie)",
            True,
        ),
        (1140, "Aquarobics", False),
        (1170, "Aquarobics", False),
        (1215, "Aquajogging", False),
    ]
    early = activity_state(data, local(12, 21, 8))
    assert early.current == ()
    assert early.next_start == local(12, 21, 8, 30)
    assert early.next_end == local(12, 21, 9)
    assert early.next_names == ("Aquabike compleet",)

    afternoon = activity_state(data, local(12, 21, 14, 10))
    assert [s.name for s in afternoon.current][0] == "Aquarobics"
    assert len(afternoon.current) == 2
    assert afternoon.next_start == local(12, 21, 19)

    eve = activity_state(data, local(12, 24, 21))
    assert eve.next_start == local(12, 27, 10)
    assert eve.next_names == ("Kinderloopmat en stormbaan",)
    assert activity_state(PoolData(data.pools, None, ()), local(12, 21, 8)).next_start is None

    assert next_change(data, local(12, 21, 8)) == local(12, 21, 8, 30)
    found = session_events(data, local(12, 23, 9, 30), local(12, 23, 10, 30))
    assert [(session.name, session.detail) for _, _, session in found] == [
        ("Peutersurvival", None),
        ("Baby- en peuterzwemmen", "Kinderen van 2 tot 4 jaar"),
        ("Baby- en peuterzwemmen", "Kinderen van 1 tot 2 jaar"),
    ]


def test_payload_has_activities_and_prices(data: PoolData) -> None:
    """The card payload carries sessions per day, programmes and prices."""
    payload = schedule_payload(data, local(12, 24, 9))
    christmas = payload["days"][1]
    assert christmas["date"] == "2026-12-25"
    assert christmas["adjusted"]
    assert christmas["closed"] == ["Vr 25 december Gesloten – 1e kerstdag"]
    assert christmas["sessions"] == []
    assert payload["pools"][0]["days"][1]["slots"] == []
    first = payload["days"][0]["sessions"][0]
    assert first == {
        "start": "2026-12-24T10:00:00+01:00",
        "end": "2026-12-24T12:00:00+01:00",
        "name": "Kinderspelletjes",
        "detail": None,
        "special": True,
    }
    assert payload["has_activities"]
    assert payload["programmes"][0]["url"] == HOLIDAY_URL
    assert payload["prices"][0]["prices"][2] == {
        "name": "Losse baden vanaf 3 jaar",
        "text": "€ 4,00",
        "amount": 4.0,
    }
    assert payload["prices_url"].endswith("/prijzen-en-abonnementen-zwembad")
