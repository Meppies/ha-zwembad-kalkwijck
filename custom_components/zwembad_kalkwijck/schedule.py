"""Schedule arithmetic: the regular week with the notice applied to it."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any

from .const import MINUTES_PER_DAY, PAGE_URL, POOL_TZ
from .models import Notice, Pool, PoolData, Slot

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


def is_adjusted(notice: Notice | None, day: date) -> bool:
    """Return whether the notice changes the schedule of this day."""
    return notice is not None and any(
        item.applied and item.day == day for item in notice.items
    )


def slots_for(pool: Pool, notice: Notice | None, day: date) -> tuple[Slot, ...]:
    """Return the day's periods: replaced by openings, then cut by closures."""
    slots = list(pool.week[day.weekday()])
    items = [item for item in notice.items if item.day == day] if notice else []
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


def state_at(pool: Pool, notice: Notice | None, now: datetime) -> PoolState:
    """Return open or closed, the activity and the next changes at a moment."""
    local = now.astimezone(POOL_TZ)
    today = local.date()
    minute = local.hour * 60 + local.minute
    slots = slots_for(pool, notice, today)
    spans = _merged(slots)
    current = next((span for span in spans if span[0] <= minute < span[1]), None)
    labels = [
        slot.label for slot in slots if slot.label and slot.start <= minute < slot.end
    ]

    next_opening = next((at(today, span[0]) for span in spans if span[0] > minute), None)
    offset = 1
    while next_opening is None and offset <= LOOKAHEAD_DAYS:
        day = today + timedelta(days=offset)
        if later := _merged(slots_for(pool, notice, day)):
            next_opening = at(day, later[0][0])
        offset += 1

    return PoolState(
        is_open=current is not None,
        activity=", ".join(labels) if labels and current else None,
        current_start=at(today, current[0]) if current else None,
        closes_at=at(today, current[1]) if current else None,
        next_opening=next_opening,
    )


def next_change(data: PoolData, now: datetime) -> datetime:
    """Return the first moment after now at which any entity state changes."""
    local = now.astimezone(POOL_TZ)
    minute = local.hour * 60 + local.minute
    boundaries = {
        edge
        for pool in data.pools
        for slot in slots_for(pool, data.notice, local.date())
        for edge in (slot.start, slot.end)
        if edge > minute
    }
    return at(local.date(), min(boundaries, default=MINUTES_PER_DAY))


def events(
    pool: Pool, notice: Notice | None, start: datetime, end: datetime
) -> list[tuple[datetime, datetime, Slot]]:
    """Return every period that overlaps the range, oldest first."""
    found: list[tuple[datetime, datetime, Slot]] = []
    day = start.astimezone(POOL_TZ).date()
    last = end.astimezone(POOL_TZ).date()
    while day <= last:
        for slot in slots_for(pool, notice, day):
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
    return {
        "url": PAGE_URL,
        "generated": now.astimezone(POOL_TZ).isoformat(),
        "pools": [
            {
                "key": pool.key,
                "name": pool.name,
                "days": [
                    {
                        "date": day.isoformat(),
                        "adjusted": is_adjusted(notice, day),
                        "slots": [
                            {
                                "start": at(day, slot.start).isoformat(),
                                "end": at(day, slot.end).isoformat(),
                                "label": slot.label,
                            }
                            for slot in slots_for(pool, notice, day)
                        ],
                    }
                    for day in dates
                ],
            }
            for pool in data.pools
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
