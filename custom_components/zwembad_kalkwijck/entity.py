"""Base entities and the helper that follows pools appearing on the page."""

from __future__ import annotations

from collections.abc import Callable, Iterable

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import CENTRE_KEY, CENTRE_NAME, DOMAIN, MANUFACTURER, PAGE_URL
from .coordinator import KalkwijckConfigEntry, KalkwijckCoordinator
from .models import Pool
from .schedule import PoolState, state_at


class CentreEntity(CoordinatorEntity[KalkwijckCoordinator]):
    """Entity about the sports centre as a whole."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: KalkwijckCoordinator, key: str) -> None:
        super().__init__(coordinator)
        entry_id = coordinator.config_entry.entry_id
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry_id}_{CENTRE_KEY}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{entry_id}_{CENTRE_KEY}")},
            name=CENTRE_NAME,
            manufacturer=MANUFACTURER,
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=PAGE_URL,
        )


class PoolEntity(CoordinatorEntity[KalkwijckCoordinator]):
    """Entity about one pool; unavailable when the page drops the pool."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: KalkwijckCoordinator, pool: Pool, key: str
    ) -> None:
        super().__init__(coordinator)
        entry_id = coordinator.config_entry.entry_id
        self._pool_key = pool.key
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry_id}_{pool.key}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{entry_id}_{pool.key}")},
            name=pool.name,
            manufacturer=MANUFACTURER,
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=PAGE_URL,
        )

    @property
    def pool(self) -> Pool | None:
        """Return this entity's pool as the page lists it now."""
        return self.coordinator.data.pool(self._pool_key)

    @property
    def available(self) -> bool:
        """Return False when the page is unreachable or lost this pool."""
        return super().available and self.pool is not None

    @property
    def pool_state(self) -> PoolState | None:
        """Return what the pool is doing right now."""
        if (pool := self.pool) is None:
            return None
        return state_at(pool, self.coordinator.data.adjustments, dt_util.utcnow())


@callback
def async_follow_pools(
    entry: KalkwijckConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
    factory: Callable[[KalkwijckCoordinator, Pool], Iterable[Entity]],
) -> None:
    """Add entities for every pool now and for pools that appear later."""
    coordinator = entry.runtime_data
    known: set[str] = set()

    @callback
    def _async_add_new() -> None:
        pools = coordinator.data.pools
        known.intersection_update(pool.key for pool in pools)
        new = [pool for pool in pools if pool.key not in known]
        known.update(pool.key for pool in new)
        if new:
            async_add_entities(
                entity for pool in new for entity in factory(coordinator, pool)
            )

    _async_add_new()
    entry.async_on_unload(coordinator.async_add_listener(_async_add_new))
