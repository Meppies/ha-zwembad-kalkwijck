"""Schedule arithmetic: the regular week with the notice applied to it."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any

from .const import ACTIVITIES_URL, MINUTES_PER_DAY, PAGE_URL, POOL_TZ, PRICES_URL
from .models import NoticeItem, Pool, PoolData, Slot

type Adjustments = Sequence[NoticeItem]

LOOKAHEAD_DAYS = 14


@dataclass(frozen=True, slots=True)
class PoolState:
    """What a pool is doing at one moment."""

    is_open: bool
    activity: str | None
    current_start: datetime | None
    closes_at: datetime | None
    next_opening: datetime | None


def at(day: date, minutes: int) -> datetime:
    """Return the wall-clock moment on a day in the pool's time zone."""
    return datetime.combine(day, time.min, POOL_TZ) + timedelta(minutes=minutes)


def is_adjusted(adjustments: Adjustments, day: date) -> bool:
    """Return whether a notice or a holiday programme changes this day."""
    return any(item.applied and item.day == day for item in adjustments)


def slots_for(pool: Pool, adjustments: Adjustments, day: date) -> tuple[Slot, ...]:
    """Return the day's periods: replaced by openings, then cut by closures."""
    slots = list(pool.week[day.weekday()])
    items = [item for item in adjustments if item.day == day]
    if openings := [slot for item in items for slot in item.openings]:
        slots = openings
    for item in items:
        for closed_from, closed_to in item.closures:
            remaining: list[Slot] = []
            for slot in slots:
                if slot.start < closed_from:
                    remaining.append(
                        Slot(slot.start, min(slot.end, closed_from), slot.label)
                    )
                if slot.end > closed_to:
                    remaining.append(
                        Slot(max(slot.start, closed_to), slot.end, slot.label)
                    )
            slots = remaining
    return tuple(sorted(slots, key=lambda slot: (slot.start, slot.end)))


def _merged(slots: tuple[Slot, ...]) -> list[tuple[int, int]]:
    """Join overlapping and touching periods into spans of being open."""
    spans: list[tuple[int, int]] = []
    for slot in slots:
        if spans and slot.start <= spans[-1][1]:
            spans[-1] = (spans[-1][0], max(spans[-1][1], slot.end))
        else:
            spans.append((slot.start, slot.end))
    return spans


def state_at(pool: Pool, adjustments: Adjustments, now: datetime) -> PoolState:
    """Return open or closed, the activity and the next changes at a moment."""
    local = now.astimezone(POOL_TZ)
    today = local.date()
    minute = local.hour * 60 + local.minute
    slots = slots_for(pool, adjustments, today)
    spans = _merged(slots)
    current = next((span for span in spans if span[0] <= minute < span[1]), None)
    labels = [
        slot.label for slot in slots if slot.label and slot.start <= minute < slot.end
    ]

    next_opening = next((at(today, span[0]) for span in spans if span[0] > minute), None)
    offset = 1
    while next_opening is None and offset <= LOOKAHEAD_DAYS:
        day = today + timedelta(days=offset)
        if later := _merged(slots_for(pool, adjustments, day)):
            next_opening = at(day, later[0][0])
        offset += 1

    return PoolState(
        is_open=current is not None,
        activity=", ".join(labels) if labels and current else None,
        current_start=at(today, current[0]) if current else None,
        closes_at=at(today, current[1]) if current else None,
        next_opening=next_opening,
    )


@dataclass(frozen=True, slots=True)
class Session:
    """A class or holiday activity on one day, in minutes after midnight."""

    start: int
    end: int
    name: str
    detail: str | None
    special: bool


@dataclass(frozen=True, slots=True)
class ActivityState:
    """The classes and activities running now and the first one after now."""

    current: tuple[Session, ...]
    next_start: datetime | None
    next_end: datetime | None
    next_names: tuple[str, ...]


def sessions_for(data: PoolData, day: date) -> tuple[Session, ...]:
    """Return the day's classes and holiday activities; closures drop classes."""
    closures = [
        closure for item in data.adjustments if item.day == day for closure in item.closures
    ]
    sessions = [
        Session(slot.start, slot.end, activity.name, slot.label, special=False)
        for activity in data.activities
        for weekday, slot in activity.sessions
        if weekday == day.weekday()
        and not any(slot.start < closed_to and slot.end > closed_from for closed_from, closed_to in closures)
    ]
    sessions.extend(
        Session(event.start, event.end, event.name, None, special=True)
        for programme in data.programmes
        for event in programme.events
        if event.day == day
    )
    return tuple(sorted(sessions, key=lambda session: (session.start, session.end, session.name)))


def activity_state(data: PoolData, now: datetime) -> ActivityState:
    """Return what runs now and what starts next, up to 14 days ahead."""
    local = now.astimezone(POOL_TZ)
    today = local.date()
    minute = local.hour * 60 + local.minute
    current = tuple(s for s in sessions_for(data, today) if s.start <= minute < s.end)
    for offset in range(LOOKAHEAD_DAYS + 1):
        day = today + timedelta(days=offset)
        later = [s for s in sessions_for(data, day) if offset or s.start > minute]
        if later:
            first = [s for s in later if s.start == later[0].start]
            return ActivityState(
                current,
                at(day, first[0].start),
                at(day, min(s.end for s in first)),
                tuple(s.name for s in first),
            )
    return ActivityState(current, None, None, ())


def next_change(data: PoolData, now: datetime) -> datetime:
    """Return the first moment after now at which any entity state changes."""
    local = now.astimezone(POOL_TZ)
    minute = local.hour * 60 + local.minute
    periods: list[Slot | Session] = [
        slot for pool in data.pools for slot in slots_for(pool, data.adjustments, local.date())
    ]
    periods.extend(sessions_for(data, local.date()))
    boundaries = {
        edge for period in periods for edge in (period.start, period.end) if edge > minute
    }
    return at(local.date(), min(boundaries, default=MINUTES_PER_DAY))


def session_events(
    data: PoolData, start: datetime, end: datetime
) -> list[tuple[datetime, datetime, Session]]:
    """Return every class and holiday activity that overlaps the range."""
    found: list[tuple[datetime, datetime, Session]] = []
    day = start.astimezone(POOL_TZ).date()
    last = end.astimezone(POOL_TZ).date()
    while day <= last:
        for session in sessions_for(data, day):
            begins, finishes = at(day, session.start), at(day, session.end)
            if finishes > start and begins < end:
                found.append((begins, finishes, session))
        day += timedelta(days=1)
    return found


def events(
    pool: Pool, adjustments: Adjustments, start: datetime, end: datetime
) -> list[tuple[datetime, datetime, Slot]]:
    """Return every period that overlaps the range, oldest first."""
    found: list[tuple[datetime, datetime, Slot]] = []
    day = start.astimezone(POOL_TZ).date()
    last = end.astimezone(POOL_TZ).date()
    while day <= last:
        for slot in slots_for(pool, adjustments, day):
            begins, finishes = at(day, slot.start), at(day, slot.end)
            if finishes > start and begins < end:
                found.append((begins, finishes, slot))
        day += timedelta(days=1)
    return found


def schedule_payload(data: PoolData, now: datetime, days: int = 7) -> dict[str, Any]:
    """Return the coming days as plain JSON for the card and diagnostics."""
    today = now.astimezone(POOL_TZ).date()
    dates = [today + timedelta(days=offset) for offset in range(days)]
    notice = data.notice
    adjustments = data.adjustments
    return {
        "url": PAGE_URL,
        "activities_url": ACTIVITIES_URL,
        "prices_url": PRICES_URL,
        "generated": now.astimezone(POOL_TZ).isoformat(),
        "pools": [
            {
                "key": pool.key,
                "name": pool.name,
                "days": [
                    {
                        "date": day.isoformat(),
                        "adjusted": is_adjusted(adjustments, day),
                        "slots": [
                            {
                                "start": at(day, slot.start).isoformat(),
                                "end": at(day, slot.end).isoformat(),
                                "label": slot.label,
                            }
                            for slot in slots_for(pool, adjustments, day)
                        ],
                    }
                    for day in dates
                ],
            }
            for pool in data.pools
        ],
        "days": [
            {
                "date": day.isoformat(),
                "adjusted": is_adjusted(adjustments, day),
                "closed": [item.text for item in adjustments if item.day == day and item.applied],
                "sessions": [
                    {
                        "start": at(day, session.start).isoformat(),
                        "end": at(day, session.end).isoformat(),
                        "name": session.name,
                        "detail": session.detail,
                        "special": session.special,
                    }
                    for session in sessions_for(data, day)
                ],
            }
            for day in dates
        ],
        "has_activities": bool(data.activities or data.programmes),
        "programmes": [
            {"title": programme.title, "url": programme.url, "notes": list(programme.notes)}
            for programme in data.programmes
        ],
        "prices": [
            {
                "name": category.name,
                "prices": [
                    {"name": price.name, "text": price.text, "amount": price.amount}
                    for price in category.prices
                ],
            }
            for category in data.prices
        ],
        "notice": None
        if notice is None
        else {
            "title": notice.title,
            "items": [
                {
                    "text": item.text,
                    "heading": item.heading,
                    "date": item.day.isoformat() if item.day else None,
                    "applied": item.applied,
                    "unprocessed": list(item.unprocessed),
                }
                for item in notice.items
            ],
            "paragraphs": list(notice.paragraphs),
        },
        "remarks": list(data.remarks),
    }
