"""Binary sensors: a pool is open, and adjusted hours are announced."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.components.binary_sensor.const import BinarySensorDeviceClass
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import KalkwijckConfigEntry, KalkwijckCoordinator
from .entity import CentreEntity, PoolEntity, async_follow_pools
from .models import Pool

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: KalkwijckConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the binary sensors of the centre and of every pool."""
    async_add_entities([AdjustedHoursBinarySensor(entry.runtime_data)])
    async_follow_pools(
        entry, async_add_entities, lambda coord, pool: [PoolOpenBinarySensor(coord, pool)]
    )


class PoolOpenBinarySensor(PoolEntity, BinarySensorEntity):
    """On while the pool is open according to the schedule."""

    _attr_device_class = BinarySensorDeviceClass.OPENING

    def __init__(self, coordinator: KalkwijckCoordinator, pool: Pool) -> None:
        super().__init__(coordinator, pool, "open")

    @property
    def is_on(self) -> bool | None:
        """Return whether the pool is open now."""
        state = self.pool_state
        return state.is_open if state else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return the running period and what it is for."""
        if (state := self.pool_state) is None:
            return None
        return {
            "activity": state.activity,
            "open_since": state.current_start,
            "closes_at": state.closes_at,
            "next_opening": state.next_opening,
        }


class AdjustedHoursBinarySensor(CentreEntity, BinarySensorEntity):
    """On while the page shows a notice with adjusted opening hours."""

    def __init__(self, coordinator: KalkwijckCoordinator) -> None:
        super().__init__(coordinator, "adjusted_hours")

    @property
    def is_on(self) -> bool:
        """Return whether a notice is shown."""
        return self.coordinator.data.notice is not None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return which days the notice changes in the schedule."""
        if (notice := self.coordinator.data.notice) is None:
            return None
        return {
            "title": notice.title,
            "adjusted_dates": sorted(
                {item.day.isoformat() for item in notice.items if item.applied and item.day}
            ),
        }
