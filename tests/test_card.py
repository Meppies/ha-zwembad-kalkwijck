"""Card registration against a real storage-mode dashboard collection."""

import json
from pathlib import Path
import re
from unittest.mock import patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.zwembad_kalkwijck import card
from custom_components.zwembad_kalkwijck.const import DOMAIN, ENTRY_TITLE
from homeassistant.components.lovelace.const import LOVELACE_DATA
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component

ROOT = Path(card.__file__).parent
VERSION = json.loads((ROOT / "manifest.json").read_text())["version"]
URL = f"{card.CARD_URL}?v={VERSION}"


def resource_urls(hass: HomeAssistant) -> list[str]:
    """Return the URLs of all dashboard resources."""
    return [item["url"] for item in hass.data[LOVELACE_DATA].resources.async_items()]


async def add_entry(hass: HomeAssistant) -> MockConfigEntry:
    """Set up the integration."""
    config_entry = MockConfigEntry(domain=DOMAIN, title=ENTRY_TITLE, data={})
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    return config_entry


async def test_resource_lifecycle(hass: HomeAssistant, mock_page: AiohttpClientMocker) -> None:
    """One resource is created, kept across reloads and removed with the entry."""
    assert await async_setup_component(hass, "lovelace", {})
    resources = hass.data[LOVELACE_DATA].resources
    await resources.async_create_item({"res_type": "module", "url": "/local/other.js"})
    await resources.async_create_item({"res_type": "module", "url": f"{card.CARD_URL}?v=0.0.1"})
    await resources.async_create_item({"res_type": "module", "url": card.CARD_URL})

    hass.config.components.add("frontend")
    with (
        patch.object(card, "add_extra_js_url") as add_module,
        patch.object(card, "remove_extra_js_url") as remove_module,
    ):
        config_entry = await add_entry(hass)
        add_module.assert_called_once_with(hass, URL)
        assert resource_urls(hass) == ["/local/other.js", URL]

        assert await hass.config_entries.async_reload(config_entry.entry_id)
        await hass.async_block_till_done()
        assert resource_urls(hass) == ["/local/other.js", URL]
        add_module.assert_called_once()

        assert await hass.config_entries.async_remove(config_entry.entry_id)
        await hass.async_block_till_done()
        remove_module.assert_called_once_with(hass, URL)
    assert resource_urls(hass) == ["/local/other.js"]


async def test_resource_created_when_absent(
    hass: HomeAssistant, mock_page: AiohttpClientMocker
) -> None:
    """With no earlier resource a new one is created; an equal one is kept."""
    assert await async_setup_component(hass, "lovelace", {})
    await add_entry(hass)
    assert resource_urls(hass) == [URL]
    await card._async_sync_resource(hass, URL)  # noqa: SLF001
    assert resource_urls(hass) == [URL]


async def test_yaml_mode_is_left_alone(
    hass: HomeAssistant, mock_page: AiohttpClientMocker
) -> None:
    """YAML resources are not touched, and setup works without dashboards."""
    assert await async_setup_component(
        hass, "lovelace", {"lovelace": {"resource_mode": "yaml", "resources": []}}
    )
    config_entry = await add_entry(hass)
    assert resource_urls(hass) == []
    assert await hass.config_entries.async_remove(config_entry.entry_id)


async def test_failure_does_not_block_setup(
    hass: HomeAssistant, mock_page: AiohttpClientMocker, caplog: pytest.LogCaptureFixture
) -> None:
    """A failing registration or removal is logged, nothing more."""
    with patch.object(card, "_async_sync_resource", side_effect=RuntimeError("boom")):
        config_entry = await add_entry(hass)
        assert "Could not register the dashboard card" in caplog.text
        assert await hass.config_entries.async_remove(config_entry.entry_id)
        assert "Could not remove the dashboard card registration" in caplog.text


def test_card_file_matches_manifest() -> None:
    """The card carries the manifest version and defines each method once."""
    source = (ROOT / "www" / card.CARD_FILE).read_text(encoding="utf-8")
    assert f'const VERSION = "{VERSION}";' in source
    methods = re.findall(r"^  (?:static |async )?(_?[a-zA-Z]+)\(", source, flags=re.MULTILINE)
    duplicates = {name for name in methods if methods.count(name) > 1}
    assert duplicates <= {"hass"}, duplicates


def test_translations_have_the_same_keys() -> None:
    """Dutch and English translation files cover the same keys."""

    def keys(node: object, prefix: str = "") -> set[str]:
        if not isinstance(node, dict):
            return {prefix}
        return {key for name, value in node.items() for key in keys(value, f"{prefix}.{name}")}

    english = json.loads((ROOT / "translations" / "en.json").read_text(encoding="utf-8"))
    dutch = json.loads((ROOT / "translations" / "nl.json").read_text(encoding="utf-8"))
    assert keys(english) == keys(dutch)
    assert not (ROOT / "strings.json").exists()
