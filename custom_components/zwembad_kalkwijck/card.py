"""Serve the dashboard card and register it with the frontend.

Why both a frontend module and a dashboard resource: see README, "The card".
"""

from __future__ import annotations

import logging
from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url, remove_extra_js_url
from homeassistant.components.http.server import StaticPathConfig
from homeassistant.components.lovelace.const import LOVELACE_DATA
from homeassistant.components.lovelace.resources import ResourceStorageCollection
from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_integration
from homeassistant.util.hass_dict import HassKey

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

CARD_FILE = "zwembad-kalkwijck-card.js"
CARD_URL = f"/{DOMAIN}/{CARD_FILE}"
DATA_CARD_URL: HassKey[str] = HassKey(f"{DOMAIN}_card_url")


async def async_register_card(hass: HomeAssistant) -> None:
    """Serve the card and register it; a failure never blocks setup."""
    if DATA_CARD_URL in hass.data:
        return
    try:
        integration = await async_get_integration(hass, DOMAIN)
        url = f"{CARD_URL}?v={integration.version}"
        path = Path(__file__).parent / "www" / CARD_FILE
        await hass.http.async_register_static_paths(
            [StaticPathConfig(CARD_URL, str(path), cache_headers=False)]
        )
        hass.data[DATA_CARD_URL] = url
        if "frontend" in hass.config.components:
            add_extra_js_url(hass, url)
        await _async_sync_resource(hass, url)
    except Exception:
        _LOGGER.exception("Could not register the dashboard card")


async def async_unregister_card(hass: HomeAssistant) -> None:
    """Remove the dashboard resource and the frontend module."""
    try:
        url = hass.data.pop(DATA_CARD_URL, None)
        if url is not None and "frontend" in hass.config.components:
            remove_extra_js_url(hass, url)
        await _async_sync_resource(hass, None)
    except Exception:
        _LOGGER.exception("Could not remove the dashboard card registration")


async def _async_sync_resource(hass: HomeAssistant, url: str | None) -> None:
    """Keep exactly one resource for the card, or none when url is None."""
    lovelace = hass.data.get(LOVELACE_DATA)
    if lovelace is None or not isinstance(
        resources := lovelace.resources, ResourceStorageCollection
    ):
        _LOGGER.debug("Dashboards are in YAML mode; add %s as a resource by hand", url)
        return
    await resources.async_get_info()
    ours = [
        item for item in resources.async_items() if item["url"].split("?")[0] == CARD_URL
    ]
    keep = ours[0] if ours and url is not None else None
    for item in ours:
        if item is not keep:
            await resources.async_delete_item(item["id"])
    if url is None:
        return
    if keep is None:
        await resources.async_create_item({"res_type": "module", "url": url})
    elif keep["url"] != url:
        await resources.async_update_item(keep["id"], {"res_type": "module", "url": url})
