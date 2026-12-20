"""Diagnostics: the parsed page and the schedule derived from it."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .coordinator import KalkwijckConfigEntry
from .schedule import schedule_payload


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: KalkwijckConfigEntry
) -> dict[str, Any]:
    """Return what was read from the page; it holds no personal data."""
    coordinator = entry.runtime_data
    last = coordinator.last_success
    return {
        "last_success": last.isoformat() if last else None,
        "parsed": asdict(coordinator.data),
        "schedule": schedule_payload(coordinator.data, dt_util.utcnow()),
    }
