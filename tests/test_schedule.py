"""Schedule arithmetic on the captured page."""

from datetime import date, datetime

import pytest

from custom_components.zwembad_kalkwijck.const import POOL_TZ
from custom_components.zwembad_kalkwijck.models import (
    Notice,
    NoticeItem,
    Pool,
    PoolData,
    Slot,
)
from custom_components.zwembad_kalkwijck.parser import parse_page
from custom_components.zwembad_kalkwijck.schedule import (
    events,
    is_adjusted,
    next_change,
    schedule_payload,
    slots_for,
    state_at,
)


@pytest.fixture
def data(page_html: str) -> PoolData:
    """Return the parsed page as of 20 December 2026."""
    return parse_page(page_html, date(2026, 12, 20))


def local(day: int, hour: int, minute: int = 0) -> datetime:
    """Return a moment in December 2026 in the pool's zone."""
    return datetime(2026, 12, day, hour, minute, tzinfo=POOL_TZ)


def test_closure_cuts_periods(data: PoolData) -> None:
    """Thursday 17 December loses 15.30-18.00; a regular Thursday does not."""
    main, warm = data.pools
    assert slots_for(main, data.notice, date(2026, 12, 17)) == (Slot(600, 870), Slot(1140, 1210))
    friday = slots_for(main, data.notice, date(2026, 12, 18))
    assert friday == (Slot(420, 870), Slot(1230, 1260, "vrouwenzwemmen"))
    assert slots_for(warm, data.notice, date(2026, 12, 24)) == warm.week[3]
    assert is_adjusted(data.notice, date(2026, 12, 17))
    assert not is_adjusted(data.notice, date(2026, 12, 24))
    assert not is_adjusted(None, date(2026, 12, 17))


def test_closure_splits_and_opening_replaces() -> None:
    """A closure in the middle splits a period; an opening replaces the day."""
    pool = Pool("bad", "Bad", ((Slot(420, 900, "banen"),),) * 7)
    day = date(2026, 12, 21)
    split = Notice(None, (NoticeItem("x", day, closures=((600, 660),)),), ())
    assert slots_for(pool, split, day) == (Slot(420, 600, "banen"), Slot(660, 900, "banen"))
    replaced = Notice(
        None, (NoticeItem("x", day, closures=((0, 540),), openings=(Slot(480, 720),)),), ()
    )
    assert slots_for(pool, replaced, day) == (Slot(540, 720),)
    assert slots_for(pool, replaced, date(2026, 12, 22)) == (Slot(420, 900, "banen"),)


def test_state_open_and_closed(data: PoolData) -> None:
    """Open, between periods, after closing and across back-to-back periods."""
    main = data.pools[0]
    morning = state_at(main, data.notice, local(21, 8))
    assert morning.is_open
    assert morning.activity is None
    assert morning.current_start == local(21, 7)
    assert morning.closes_at == local(21, 13, 15)
    assert morning.next_opening == local(21, 13, 45)

    gap = state_at(main, data.notice, local(21, 13, 30))
    assert not gap.is_open
    assert gap.closes_at is None
    assert gap.next_opening == local(21, 13, 45)

    night = state_at(main, data.notice, local(21, 22))
    assert night.next_opening == local(22, 7)

    tuesday = state_at(main, data.notice, local(22, 11))
    assert tuesday.closes_at == local(22, 14, 45)
    assert state_at(main, data.notice, local(22, 14)).activity == "1/2 bad"
    assert state_at(main, data.notice, local(26, 10, 30)).activity == "oefenuur lessers"
    assert state_at(main, data.notice, local(26, 9, 30)).closes_at == local(26, 16, 30)
    assert not state_at(main, data.notice, local(22, 14, 45)).is_open


def test_state_without_any_opening() -> None:
    """A pool with an empty week has no next opening."""
    pool = Pool("leeg", "Leeg", ((),) * 7)
    state = state_at(pool, None, local(21, 8))
    assert not state.is_open
    assert state.next_opening is None


def test_next_change(data: PoolData) -> None:
    """The next wake-up is the first edge of any pool, else midnight."""
    assert next_change(data, local(21, 8)) == local(21, 13, 15)
    assert next_change(data, local(21, 13, 15)) == local(21, 13, 45)
    assert next_change(data, local(21, 21)) == local(22, 0)


def test_events(data: PoolData) -> None:
    """Events cover the range and carry their period."""
    main = data.pools[0]
    found = events(main, data.notice, local(21, 12), local(22, 8))
    assert [(start, end) for start, end, _ in found] == [
        (local(21, 7), local(21, 13, 15)),
        (local(21, 13, 45), local(21, 14, 45)),
        (local(21, 19), local(21, 20, 15)),
        (local(22, 7), local(22, 9, 15)),
    ]


def test_payload(data: PoolData) -> None:
    """The card payload lists seven dated days per pool and the notice."""
    payload = schedule_payload(data, local(17, 9))
    main = payload["pools"][0]
    assert main["key"] == "wedstrijdbad_buitenbad"
    assert [day["date"] for day in main["days"]][::6] == ["2026-12-17", "2026-12-23"]
    assert main["days"][0]["adjusted"]
    assert main["days"][0]["slots"][0] == {
        "start": "2026-12-17T10:00:00+01:00",
        "end": "2026-12-17T14:30:00+01:00",
        "label": None,
    }
    assert payload["notice"]["items"][0]["applied"]
    assert payload["notice"]["items"][0]["date"] == "2026-12-17"
    assert payload["notice"]["items"][0]["heading"] == "Donderdag 17 december"
    assert len(payload["remarks"]) == 2
    bare = schedule_payload(PoolData(data.pools, None, ()), local(17, 9), days=1)
    assert bare["notice"] is None
    assert len(bare["pools"][1]["days"]) == 1
