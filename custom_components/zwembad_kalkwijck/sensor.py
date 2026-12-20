"""Sensors: pool state, classes and activities, prices and the notice."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.typing import StateType
from homeassistant.util import dt as dt_util

from .const import POOL_TZ
from .coordinator import KalkwijckConfigEntry, KalkwijckCoordinator
from .entity import CentreEntity, PoolEntity, async_follow_pools
from .models import Pool
from .schedule import PoolState, Session, activity_state, is_adjusted, slots_for

PARALLEL_UPDATES = 0
MAX_STATE_LENGTH = 255


@dataclass(frozen=True, kw_only=True)
class PoolSensorDescription(SensorEntityDescription):
    """Describe a sensor that reads one field of the pool's state."""

    value_fn: Callable[[PoolState], StateType | datetime]


POOL_SENSORS: tuple[PoolSensorDescription, ...] = (
    PoolSensorDescription(
        key="closes_at",
        translation_key="closes_at",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda state: state.closes_at,
    ),
    PoolSensorDescription(
        key="next_opening",
        translation_key="next_opening",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda state: state.next_opening,
    ),
    PoolSensorDescription(
        key="activity",
        translation_key="activity",
        value_fn=lambda state: state.activity,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: KalkwijckConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the sensors of the centre and of every pool."""
    coordinator = entry.runtime_data
    async_add_entities(
        [
            NoticeSensor(coordinator),
            CurrentActivitiesSensor(coordinator),
            NextActivitySensor(coordinator),
            PricesSensor(coordinator),
            LastUpdateSensor(coordinator),
        ]
    )
    async_follow_pools(
        entry,
        async_add_entities,
        lambda coord, pool: [
            *(PoolSensor(coord, pool, description) for description in POOL_SENSORS),
            SlotsTodaySensor(coord, pool),
        ],
    )


class PoolSensor(PoolEntity, SensorEntity):
    """One field of the pool's current state."""

    entity_description: PoolSensorDescription

    def __init__(
        self,
        coordinator: KalkwijckCoordinator,
        pool: Pool,
        description: PoolSensorDescription,
    ) -> None:
        super().__init__(coordinator, pool, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> StateType | datetime:
        """Return the field, or None when it does not apply now."""
        state = self.pool_state
        return self.entity_description.value_fn(state) if state else None


class SlotsTodaySensor(PoolEntity, SensorEntity):
    """Number of opening periods today, with the periods as attribute."""

    _unrecorded_attributes = frozenset({"slots"})

    def __init__(self, coordinator: KalkwijckCoordinator, pool: Pool) -> None:
        super().__init__(coordinator, pool, "slots_today")

    @property
    def native_value(self) -> int | None:
        """Return how many periods the pool is open today."""
        slots = self.extra_state_attributes
        return len(slots["slots"]) if slots else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return today's periods as HH:MM pairs and whether they are adjusted."""
        if (pool := self.pool) is None:
            return None
        adjustments = self.coordinator.data.adjustments
        today = dt_util.now(POOL_TZ).date()
        return {
            "adjusted": is_adjusted(adjustments, today),
            "slots": [
                {
                    "start": f"{slot.start // 60:02d}:{slot.start % 60:02d}",
                    "end": f"{slot.end // 60:02d}:{slot.end % 60:02d}",
                    "label": slot.label,
                }
                for slot in slots_for(pool, adjustments, today)
            ],
        }


class NoticeSensor(CentreEntity, SensorEntity):
    """Title of the notice on the page; the full text is in the attributes."""

    _unrecorded_attributes = frozenset({"items", "paragraphs", "remarks"})

    def __init__(self, coordinator: KalkwijckCoordinator) -> None:
        super().__init__(coordinator, "notice")

    @property
    def native_value(self) -> str | None:
        """Return the notice title, or its first line when it has none."""
        if (notice := self.coordinator.data.notice) is None:
            return None
        lines = [notice.title, *(item.text for item in notice.items), *notice.paragraphs]
        first = next((line for line in lines if line), None)
        return first[:MAX_STATE_LENGTH] if first else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the notice lines and the standing remarks from the page."""
        data = self.coordinator.data
        notice = data.notice
        return {
            "items": [item.text for item in notice.items] if notice else [],
            "paragraphs": list(notice.paragraphs) if notice else [],
            "remarks": list(data.remarks),
        }


def _clock(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def _session_dict(session: Session) -> dict[str, Any]:
    return {
        "start": _clock(session.start),
        "end": _clock(session.end),
        "name": session.name,
        "detail": session.detail,
        "special": session.special,
    }


class CurrentActivitiesSensor(CentreEntity, SensorEntity):
    """Names of the classes and holiday activities that run now."""

    _unrecorded_attributes = frozenset({"sessions"})

    def __init__(self, coordinator: KalkwijckCoordinator) -> None:
        super().__init__(coordinator, "current_activities")

    @property
    def native_value(self) -> str | None:
        """Return the names joined by a comma, or None when nothing runs."""
        current = activity_state(self.coordinator.data, dt_util.utcnow()).current
        names = ", ".join(dict.fromkeys(session.name for session in current))
        return names[:MAX_STATE_LENGTH] or None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the running sessions with their times."""
        current = activity_state(self.coordinator.data, dt_util.utcnow()).current
        return {"sessions": [_session_dict(session) for session in current]}


class NextActivitySensor(CentreEntity, SensorEntity):
    """Start of the next class or holiday activity."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, coordinator: KalkwijckCoordinator) -> None:
        super().__init__(coordinator, "next_activity")

    @property
    def native_value(self) -> datetime | None:
        """Return when the next class or activity starts."""
        return activity_state(self.coordinator.data, dt_util.utcnow()).next_start

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return what starts then and when it ends."""
        state = activity_state(self.coordinator.data, dt_util.utcnow())
        return {"name": ", ".join(state.next_names) or None, "ends_at": state.next_end}


class PricesSensor(CentreEntity, SensorEntity):
    """Number of prices read; the price lists are in the attributes."""

    _unrecorded_attributes = frozenset({"categories"})

    def __init__(self, coordinator: KalkwijckCoordinator) -> None:
        super().__init__(coordinator, "prices")

    @property
    def native_value(self) -> int:
        """Return how many prices the page lists."""
        return sum(len(category.prices) for category in self.coordinator.data.prices)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return every price table as name to amount in euros."""
        return {
            "categories": {
                category.name: {price.name: price.amount for price in category.prices}
                for category in self.coordinator.data.prices
            }
        }


class LastUpdateSensor(CentreEntity, SensorEntity):
    """When the page was last read successfully."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False

    def __init__(self, coordinator: KalkwijckCoordinator) -> None:
        super().__init__(coordinator, "last_update")

    @property
    def native_value(self) -> datetime | None:
        """Return the moment of the last successful fetch."""
        return self.coordinator.last_success
