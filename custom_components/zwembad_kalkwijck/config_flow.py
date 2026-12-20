"""Config flow: confirm, read the page once, create the single entry."""

from __future__ import annotations

from typing import Any

import probatio as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util import dt as dt_util

from .api import KalkwijckClient, KalkwijckConnectionError
from .const import DOMAIN, ENTRY_TITLE, PAGE_URL, POOL_TZ
from .parser import ParseError, parse_page


class KalkwijckConfigFlow(ConfigFlow, domain=DOMAIN):
    """There is nothing to fill in; the flow only tests the page."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the confirmation and create the entry when the page reads."""
        errors: dict[str, str] = {}
        if user_input is not None:
            client = KalkwijckClient(async_get_clientsession(self.hass))
            try:
                parse_page(await client.async_fetch(), dt_util.now(POOL_TZ).date())
            except KalkwijckConnectionError:
                errors["base"] = "cannot_connect"
            except ParseError:
                errors["base"] = "layout_changed"
            else:
                return self.async_create_entry(title=ENTRY_TITLE, data={})
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({}),
            errors=errors,
            description_placeholders={"url": PAGE_URL},
        )
