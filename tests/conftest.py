"""Shared fixtures: the page as fetched on 2026-12-20 and a loaded entry."""

from pathlib import Path

from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.zwembad_kalkwijck.const import (
    ACTIVITIES_URL,
    DOMAIN,
    ENTRY_TITLE,
    OVERVIEW_URL,
    PAGE_URL,
    PRICES_URL,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

FIXTURES = Path(__file__).parent / "fixtures"
FIXTURE = FIXTURES / "page.html"
HOLIDAY_URL = "https://www.midden-groningen.nl/waterpret-de-kerstvakantie-20262027"


def fixture(name: str) -> str:
    """Return a captured page by file name."""
    return (FIXTURES / name).read_text(encoding="utf-8")


def mock_side_pages(aioclient_mock: AiohttpClientMocker, **pages: str) -> None:
    """Serve the overview, activities, prices and holiday pages; keywords override."""
    aioclient_mock.get(OVERVIEW_URL, text=pages.get("overview", fixture("overview.html")))
    aioclient_mock.get(ACTIVITIES_URL, text=pages.get("activities", fixture("activities.html")))
    aioclient_mock.get(PRICES_URL, text=pages.get("prices", fixture("prices.html")))
    aioclient_mock.get(HOLIDAY_URL, text=pages.get("holiday", fixture("holiday.html")))
# Monday 21 December 2026, 08:00 in Hoogezand: both pools are open.
MONDAY_MORNING = "2026-12-21T07:00:00+00:00"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Let Home Assistant load the integration from custom_components."""


@pytest.fixture
def page_html() -> str:
    """Return the real page, captured from the municipality's site."""
    return FIXTURE.read_text(encoding="utf-8")


@pytest.fixture
def mock_page(aioclient_mock: AiohttpClientMocker, page_html: str) -> AiohttpClientMocker:
    """Serve every captured page at its real address."""
    aioclient_mock.get(PAGE_URL, text=page_html)
    mock_side_pages(aioclient_mock)
    return aioclient_mock


@pytest.fixture
async def entry(
    hass: HomeAssistant, mock_page: AiohttpClientMocker, freezer: FrozenDateTimeFactory
) -> MockConfigEntry:
    """Return a config entry that is set up on Monday morning."""
    freezer.move_to(MONDAY_MORNING)
    config_entry = MockConfigEntry(domain=DOMAIN, title=ENTRY_TITLE, data={})
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    return config_entry


def entity_id(hass: HomeAssistant, entry: MockConfigEntry, platform: str, key: str) -> str:
    """Return the entity ID for a unique-ID suffix such as 'warmwaterbad_open'."""
    found = er.async_get(hass).async_get_entity_id(
        platform, DOMAIN, f"{entry.entry_id}_{key}"
    )
    assert found is not None, key
    return found
