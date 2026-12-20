"""Coordinator that fetches the page and wakes entities at schedule edges."""

from __future__ import annotations

from datetime import datetime
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers import device_registry as dr, issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_point_in_time
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import KalkwijckClient, KalkwijckConnectionError
from .const import (
    CENTRE_KEY,
    DOMAIN,
    ISSUE_LAYOUT_CHANGED,
    PAGE_URL,
    POOL_TZ,
    SCAN_INTERVAL,
)
from .models import PoolData
from .parser import ParseError, parse_page
from .schedule import next_change

_LOGGER = logging.getLogger(__name__)

type KalkwijckConfigEntry = ConfigEntry[KalkwijckCoordinator]


class KalkwijckCoordinator(DataUpdateCoordinator[PoolData]):
    """Hold the parsed page; poll every six hours."""

    config_entry: KalkwijckConfigEntry

    def __init__(self, hass: HomeAssistant, entry: KalkwijckConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=SCAN_INTERVAL,
        )
        self._client = KalkwijckClient(async_get_clientsession(hass))
        self._unsub_tick: CALLBACK_TYPE | None = None
        self.last_success: datetime | None = None

    async def _async_update_data(self) -> PoolData:
        """Fetch and parse; a changed layout becomes a repair issue."""
        try:
            html = await self._client.async_fetch()
        except KalkwijckConnectionError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="cannot_connect",
                translation_placeholders={"error": str(err)},
            ) from err
        try:
            data = parse_page(html, dt_util.now(POOL_TZ).date())
        except ParseError as err:
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                ISSUE_LAYOUT_CHANGED,
                is_fixable=False,
                severity=ir.IssueSeverity.ERROR,
                translation_key=ISSUE_LAYOUT_CHANGED,
                translation_placeholders={"url": PAGE_URL},
            )
            raise UpdateFailed(
                translation_domain=DOMAIN, translation_key="layout_changed"
            ) from err
        ir.async_delete_issue(self.hass, DOMAIN, ISSUE_LAYOUT_CHANGED)
        self.last_success = dt_util.utcnow()
        self._async_remove_stale_devices(data)
        self._async_schedule_tick(data)
        return data

    @callback
    def _async_remove_stale_devices(self, data: PoolData) -> None:
        """Remove the device of a pool that the page no longer lists."""
        registry = dr.async_get(self.hass)
        entry_id = self.config_entry.entry_id
        keep = {CENTRE_KEY, *(pool.key for pool in data.pools)}
        prefix = f"{entry_id}_"
        for device in dr.async_entries_for_config_entry(registry, entry_id):
            keys = {
                identifier[1].removeprefix(prefix)
                for identifier in device.identifiers
                if identifier[0] == DOMAIN
            }
            if keys and not keys & keep:
                registry.async_update_device(
                    device.id, remove_config_entry_id=entry_id
                )

    @callback
    def _async_schedule_tick(self, data: PoolData) -> None:
        """Wake the entities at the next opening, closing or midnight."""
        self._async_cancel_tick()
        self._unsub_tick = async_track_point_in_time(
            self.hass, self._async_tick, next_change(data, dt_util.utcnow())
        )

    @callback
    def _async_tick(self, _now: datetime) -> None:
        self._unsub_tick = None
        self._async_schedule_tick(self.data)
        self.async_update_listeners()

    @callback
    def _async_cancel_tick(self) -> None:
        if self._unsub_tick is not None:
            self._unsub_tick()
            self._unsub_tick = None

    async def async_shutdown(self) -> None:
        """Cancel the pending wake-up together with the polling."""
        self._async_cancel_tick()
        await super().async_shutdown()
