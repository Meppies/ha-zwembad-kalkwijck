"""Calendars: opening periods per pool, and classes and activities."""

from __future__ import annotations

from datetime import datetime, timedelta

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .coordinator import KalkwijckConfigEntry, KalkwijckCoordinator
from .entity import CentreEntity, PoolEntity, async_follow_pools
from .models import Pool, Slot
from .schedule import LOOKAHEAD_DAYS, events, session_events

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: KalkwijckConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up one calendar per pool and one for classes and activities."""
    async_add_entities([ActivitiesCalendar(entry.runtime_data)])
    async_follow_pools(
        entry, async_add_entities, lambda coord, pool: [PoolCalendar(coord, pool)]
    )


class PoolCalendar(PoolEntity, CalendarEntity):
    """Opening periods of a pool; the notice is applied to dated days."""

    def __init__(self, coordinator: KalkwijckCoordinator, pool: Pool) -> None:
        super().__init__(coordinator, pool, "opening_hours")

    def _event(self, pool: Pool, start: datetime, end: datetime, slot: Slot) -> CalendarEvent:
        """Name the event after the period's label, else after the pool."""
        label = slot.label
        summary = label[:1].upper() + label[1:] if label else pool.name
        return CalendarEvent(start=start, end=end, summary=summary)

    def _events(self, start: datetime, end: datetime) -> list[CalendarEvent]:
        if (pool := self.pool) is None:
            return []
        found = events(pool, self.coordinator.data.adjustments, start, end)
        return [self._event(pool, begins, finishes, slot) for begins, finishes, slot in found]

    @property
    def event(self) -> CalendarEvent | None:
        """Return the running period, or else the next one."""
        now = dt_util.utcnow()
        upcoming = self._events(now, now + timedelta(days=LOOKAHEAD_DAYS))
        return upcoming[0] if upcoming else None

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        """Return the periods between two moments."""
        return self._events(start_date, end_date)


class ActivitiesCalendar(CentreEntity, CalendarEntity):
    """Weekly classes and holiday activities as events."""

    def __init__(self, coordinator: KalkwijckCoordinator) -> None:
        super().__init__(coordinator, "activities")

    def _events(self, start: datetime, end: datetime) -> list[CalendarEvent]:
        return [
            CalendarEvent(
                start=begins, end=finishes, summary=session.name, description=session.detail
            )
            for begins, finishes, session in session_events(self.coordinator.data, start, end)
        ]

    @property
    def event(self) -> CalendarEvent | None:
        """Return the running class or activity, or else the next one."""
        now = dt_util.utcnow()
        upcoming = self._events(now, now + timedelta(days=LOOKAHEAD_DAYS))
        return upcoming[0] if upcoming else None

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        """Return the classes and activities between two moments."""
        return self._events(start_date, end_date)
