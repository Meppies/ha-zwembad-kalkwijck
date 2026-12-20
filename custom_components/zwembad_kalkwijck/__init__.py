"""Opening hours of swimming pool de Kalkwijck in Hoogezand."""

from __future__ import annotations

from typing import Any

import probatio as vol

from homeassistant.components.websocket_api import async_register_command
from homeassistant.components.websocket_api.connection import ActiveConnection
from homeassistant.components.websocket_api.const import ERR_NOT_FOUND
from homeassistant.components.websocket_api.decorators import websocket_command
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv, issue_registry as ir
from homeassistant.helpers.typing import ConfigType
from homeassistant.util import dt as dt_util

from .card import async_register_card, async_unregister_card
from .const import DOMAIN, ISSUE_LAYOUT_CHANGED
from .coordinator import KalkwijckConfigEntry, KalkwijckCoordinator
from .schedule import schedule_payload

PLATFORMS = [Platform.BINARY_SENSOR, Platform.CALENDAR, Platform.SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
WS_SCHEDULE = f"{DOMAIN}/schedule"


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the websocket command the card reads its data from."""
    async_register_command(hass, ws_schedule)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: KalkwijckConfigEntry) -> bool:
    """Fetch the page once, then set up entities and the card."""
    coordinator = KalkwijckCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await async_register_card(hass)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: KalkwijckConfigEntry) -> bool:
    """Unload the platforms; the coordinator stops with the entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: KalkwijckConfigEntry) -> None:
    """Remove the card registration and the repair issue with the entry."""
    ir.async_delete_issue(hass, DOMAIN, ISSUE_LAYOUT_CHANGED)
    await async_unregister_card(hass)


@websocket_command({vol.Required("type"): WS_SCHEDULE})
@callback
def ws_schedule(
    hass: HomeAssistant,
    connection: ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Send the schedule of the coming seven days to the card."""
    entries: list[KalkwijckConfigEntry] = hass.config_entries.async_loaded_entries(DOMAIN)
    if not entries:
        connection.send_error(msg["id"], ERR_NOT_FOUND, "not_loaded")
        return
    data = entries[0].runtime_data.data
    connection.send_result(msg["id"], schedule_payload(data, dt_util.utcnow()))
