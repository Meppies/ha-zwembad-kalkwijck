"""Setup, entities, wake-ups, failures and the websocket command."""

from datetime import datetime, timedelta
from typing import Any

from aiohttp import ClientError
from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker
from pytest_homeassistant_custom_component.typing import WebSocketGenerator

from custom_components.zwembad_kalkwijck.binary_sensor import PoolOpenBinarySensor
from custom_components.zwembad_kalkwijck.calendar import PoolCalendar
from custom_components.zwembad_kalkwijck.const import (
    ACTIVITIES_URL,
    DOMAIN,
    ENTRY_TITLE,
    ISSUE_LAYOUT_CHANGED,
    OVERVIEW_URL,
    PAGE_URL,
    PRICES_URL,
    SCAN_INTERVAL,
)
from custom_components.zwembad_kalkwijck.diagnostics import (
    async_get_config_entry_diagnostics,
)
from custom_components.zwembad_kalkwijck.models import Pool
from custom_components.zwembad_kalkwijck.sensor import (
    POOL_SENSORS,
    PoolSensor,
    SlotsTodaySensor,
)
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.helpers import (
    device_registry as dr,
    entity_registry as er,
    issue_registry as ir,
)
from homeassistant.util import dt as dt_util

from .conftest import entity_id, mock_side_pages

MAIN = "wedstrijdbad_buitenbad"
WARM = "warmwaterbad"


async def move_to(hass: HomeAssistant, freezer: FrozenDateTimeFactory, moment: str) -> None:
    """Jump to a moment and let timers that are due run."""
    freezer.move_to(moment)
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done()


async def test_entities_on_monday_morning(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """Every entity has the state the page implies at 08:00 on a Monday."""
    assert entry.state is ConfigEntryState.LOADED

    opened = hass.states.get(entity_id(hass, entry, "binary_sensor", f"{MAIN}_open"))
    assert opened is not None
    assert opened.state == STATE_ON
    assert opened.attributes["activity"] is None
    assert opened.attributes["closes_at"] == datetime.fromisoformat("2026-12-21T13:15:00+01:00")

    def state(platform: str, key: str) -> str:
        found = hass.states.get(entity_id(hass, entry, platform, key))
        assert found is not None
        return found.state

    assert state("sensor", f"{MAIN}_closes_at") == "2026-12-21T12:15:00+00:00"
    assert state("sensor", f"{MAIN}_next_opening") == "2026-12-21T12:45:00+00:00"
    assert state("sensor", f"{MAIN}_activity") == STATE_UNKNOWN
    assert state("sensor", f"{WARM}_closes_at") == "2026-12-21T13:45:00+00:00"
    assert state("sensor", f"{WARM}_slots_today") == "3"
    assert state("binary_sensor", "centre_adjusted_hours") == STATE_ON
    assert state("sensor", "centre_notice").startswith("Aangepaste openingstijden")
    assert state("calendar", f"{MAIN}_opening_hours") == STATE_ON

    slots = hass.states.get(entity_id(hass, entry, "sensor", f"{WARM}_slots_today"))
    assert slots is not None
    assert slots.attributes["slots"][0] == {"start": "07:00", "end": "14:45", "label": None}
    assert slots.attributes["adjusted"] is False
    notice = hass.states.get(entity_id(hass, entry, "sensor", "centre_notice"))
    assert notice is not None
    assert len(notice.attributes["items"]) == 2
    assert len(notice.attributes["remarks"]) == 2
    adjusted = hass.states.get(entity_id(hass, entry, "binary_sensor", "centre_adjusted_hours"))
    assert adjusted is not None
    assert adjusted.attributes["adjusted_dates"] == [
        "2026-12-17",
        "2026-12-18",
        "2026-12-25",
        "2026-12-26",
        "2026-12-31",
    ]

    registry = er.async_get(hass)
    last_update = registry.async_get(entity_id(hass, entry, "sensor", "centre_last_update"))
    assert last_update is not None
    assert last_update.disabled_by is er.RegistryEntryDisabler.INTEGRATION
    devices = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert {device.name for device in devices} == {
        "Sportcentrum de Kalkwijck",
        "Wedstrijdbad/buitenbad",
        "Warmwaterbad",
    }


async def test_state_follows_the_clock(
    hass: HomeAssistant, entry: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    """The pool closes at 13:15 without a new fetch, and reopens at 13:45."""
    opened = entity_id(hass, entry, "binary_sensor", f"{MAIN}_open")
    activity = entity_id(hass, entry, "sensor", f"{MAIN}_activity")

    await move_to(hass, freezer, "2026-12-21T13:15:01+01:00")
    assert hass.states.get(opened).state == STATE_OFF  # type: ignore[union-attr]
    await move_to(hass, freezer, "2026-12-21T13:45:01+01:00")
    assert hass.states.get(opened).state == STATE_ON  # type: ignore[union-attr]

    for moment in ("2026-12-21T14:45:01+01:00", "2026-12-21T19:00:01+01:00"):
        await move_to(hass, freezer, moment)
    await move_to(hass, freezer, "2026-12-23T19:15:01+01:00")
    assert hass.states.get(activity).state == "banenzwemmen"  # type: ignore[union-attr]


async def test_unavailable_and_recovery(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
    page_html: str,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A failed fetch makes entities unavailable; the next good one restores them."""
    opened = entity_id(hass, entry, "binary_sensor", f"{MAIN}_open")
    aioclient_mock.clear_requests()
    mock_side_pages(aioclient_mock)
    aioclient_mock.get(PAGE_URL, exc=ClientError("down"))
    freezer.tick(SCAN_INTERVAL + timedelta(seconds=1))
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done()
    assert hass.states.get(opened).state == STATE_UNAVAILABLE  # type: ignore[union-attr]
    assert "could not be reached" in caplog.text

    aioclient_mock.clear_requests()
    mock_side_pages(aioclient_mock)
    aioclient_mock.get(PAGE_URL, text=page_html)
    freezer.tick(SCAN_INTERVAL + timedelta(seconds=1))
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done()
    assert hass.states.get(opened).state != STATE_UNAVAILABLE  # type: ignore[union-attr]


async def test_layout_change_raises_issue(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
    page_html: str,
) -> None:
    """A page without the table creates a repair issue that clears by itself."""
    issues = ir.async_get(hass)
    aioclient_mock.clear_requests()
    mock_side_pages(aioclient_mock)
    aioclient_mock.get(PAGE_URL, text="<html><body>Nieuwe website</body></html>")
    freezer.tick(SCAN_INTERVAL + timedelta(seconds=1))
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done()
    assert issues.async_get_issue(DOMAIN, ISSUE_LAYOUT_CHANGED) is not None

    aioclient_mock.clear_requests()
    mock_side_pages(aioclient_mock)
    aioclient_mock.get(PAGE_URL, text=page_html)
    freezer.tick(SCAN_INTERVAL + timedelta(seconds=1))
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done()
    assert issues.async_get_issue(DOMAIN, ISSUE_LAYOUT_CHANGED) is None


async def test_setup_retries_when_page_is_down(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Setup is retried later when the first fetch fails."""
    aioclient_mock.get(PAGE_URL, status=503)
    config_entry = MockConfigEntry(domain=DOMAIN, title=ENTRY_TITLE, data={})
    config_entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.SETUP_RETRY


async def test_pools_come_and_go(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
    page_html: str,
) -> None:
    """A renamed column removes the old pool's device and adds the new pool."""
    old = entity_id(hass, entry, "binary_sensor", f"{WARM}_open")
    aioclient_mock.clear_requests()
    mock_side_pages(aioclient_mock)
    aioclient_mock.get(
        PAGE_URL, text=page_html.replace("Openingstijden warmwaterbad", "Openingstijden doelgroepenbad")
    )
    freezer.tick(SCAN_INTERVAL + timedelta(seconds=1))
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done()

    assert hass.states.get(old) is None
    new = hass.states.get(entity_id(hass, entry, "binary_sensor", "doelgroepenbad_open"))
    assert new is not None
    assert new.state == STATE_ON
    devices = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert "Warmwaterbad" not in {device.name for device in devices}
    assert "Doelgroepenbad" in {device.name for device in devices}


async def test_calendar_events(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """The calendar returns the week's periods, named after label or pool."""
    calendar = entity_id(hass, entry, "calendar", f"{MAIN}_opening_hours")
    response = await hass.services.async_call(
        "calendar",
        "get_events",
        {
            "entity_id": calendar,
            "start_date_time": "2026-12-23T00:00:00+01:00",
            "end_date_time": "2026-12-24T00:00:00+01:00",
        },
        blocking=True,
        return_response=True,
    )
    assert response is not None
    found: Any = response[calendar]["events"]  # type: ignore[index, call-overload]
    assert [event["summary"] for event in found] == ["Wedstrijdbad/buitenbad", "Banenzwemmen"]
    assert found[1]["start"] == "2026-12-23T19:15:00+01:00"


async def test_websocket_schedule(
    hass: HomeAssistant, entry: MockConfigEntry, hass_ws_client: WebSocketGenerator
) -> None:
    """The card's command returns the schedule, and an error once unloaded."""
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": f"{DOMAIN}/schedule"})
    message = await client.receive_json()
    assert message["success"]
    assert [pool["key"] for pool in message["result"]["pools"]] == [MAIN, WARM]
    assert message["result"]["pools"][0]["days"][0]["date"] == "2026-12-21"

    assert await hass.config_entries.async_unload(entry.entry_id)
    await client.send_json_auto_id({"type": f"{DOMAIN}/schedule"})
    message = await client.receive_json()
    assert not message["success"]
    assert message["error"]["code"] == "not_found"


async def test_diagnostics(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """Diagnostics hold the parsed page and the derived schedule."""
    result = await async_get_config_entry_diagnostics(hass, entry)
    assert result["last_success"] is not None
    assert result["parsed"]["pools"][0]["key"] == MAIN
    assert len(result["schedule"]["pools"]) == 2


async def test_unload_and_remove(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """Unloading stops the wake-ups; removing leaves nothing behind."""
    coordinator = entry.runtime_data
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED
    assert coordinator._unsub_tick is None  # noqa: SLF001
    assert await hass.config_entries.async_remove(entry.entry_id)
    assert hass.config_entries.async_entries(DOMAIN) == []


async def test_dutch_entity_names(
    hass: HomeAssistant, mock_page: AiohttpClientMocker, freezer: FrozenDateTimeFactory
) -> None:
    """With Dutch as server language the entity names are Dutch."""
    hass.config.language = "nl"
    freezer.move_to("2026-12-21T07:00:00+00:00")
    config_entry = MockConfigEntry(domain=DOMAIN, title=ENTRY_TITLE, data={})
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    closes = hass.states.get(entity_id(hass, config_entry, "sensor", f"{WARM}_closes_at"))
    assert closes is not None
    assert closes.attributes["friendly_name"] == "Warmwaterbad Sluit om"
    notice = hass.states.get(entity_id(hass, config_entry, "binary_sensor", "centre_adjusted_hours"))
    assert notice is not None
    assert notice.attributes["friendly_name"] == "Sportcentrum de Kalkwijck Afwijkende openingstijden"


async def test_page_without_notice(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
    page_html: str,
) -> None:
    """Without a banner the notice entities are off and empty."""
    start = page_html.index('<section class="node__banner"')
    end = page_html.index("</section>") + len("</section>")
    aioclient_mock.get(PAGE_URL, text=page_html[:start] + page_html[end:])
    mock_side_pages(aioclient_mock, overview="<html><body>Geen vakantie</body></html>")
    freezer.move_to("2026-12-21T07:00:00+00:00")
    config_entry = MockConfigEntry(domain=DOMAIN, title=ENTRY_TITLE, data={})
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    adjusted = hass.states.get(entity_id(hass, config_entry, "binary_sensor", "centre_adjusted_hours"))
    assert adjusted is not None
    assert adjusted.state == STATE_OFF
    assert "adjusted_dates" not in adjusted.attributes
    notice = hass.states.get(entity_id(hass, config_entry, "sensor", "centre_notice"))
    assert notice is not None
    assert notice.state == STATE_UNKNOWN
    assert notice.attributes["items"] == []


async def test_entities_of_a_vanished_pool(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """An entity whose pool left the page reports nothing instead of failing."""
    coordinator = entry.runtime_data
    gone = Pool("verdwenen", "Verdwenen", ((),) * 7)
    opened = PoolOpenBinarySensor(coordinator, gone)
    assert not opened.available
    assert opened.is_on is None
    assert opened.extra_state_attributes is None
    assert PoolSensor(coordinator, gone, POOL_SENSORS[0]).native_value is None
    slots = SlotsTodaySensor(coordinator, gone)
    assert slots.native_value is None
    assert slots.extra_state_attributes is None
    calendar = PoolCalendar(coordinator, gone)
    assert calendar.event is None
    assert await calendar.async_get_events(hass, dt_util.utcnow(), dt_util.utcnow()) == []


async def test_activity_and_price_entities(
    hass: HomeAssistant, entry: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    """Classes, holiday activities and prices are exposed on the centre device."""

    def get(platform: str, key: str) -> Any:
        found = hass.states.get(entity_id(hass, entry, platform, key))
        assert found is not None
        return found

    assert get("sensor", "centre_current_activities").state == STATE_UNKNOWN
    upcoming = get("sensor", "centre_next_activity")
    assert upcoming.state == "2026-12-21T07:30:00+00:00"
    assert upcoming.attributes["name"] == "Aquabike compleet"
    prices = get("sensor", "centre_prices")
    assert prices.state == "34"
    assert prices.attributes["categories"]["Prijzen recreatief zwemmen 2026"][
        "Losse baden vanaf 3 jaar"
    ] == 4.0

    await move_to(hass, freezer, "2026-12-21T08:30:01+01:00")
    current = get("sensor", "centre_current_activities")
    assert current.state == "Aquabike compleet"
    assert current.attributes["sessions"] == [
        {"start": "08:30", "end": "09:00", "name": "Aquabike compleet", "detail": None, "special": False}
    ]
    assert get("calendar", "centre_activities").state == STATE_ON

    calendar = entity_id(hass, entry, "calendar", "centre_activities")
    response = await hass.services.async_call(
        "calendar",
        "get_events",
        {
            "entity_id": calendar,
            "start_date_time": "2026-12-24T00:00:00+01:00",
            "end_date_time": "2026-12-26T00:00:00+01:00",
        },
        blocking=True,
        return_response=True,
    )
    assert response is not None
    found: Any = response[calendar]["events"]  # type: ignore[index, call-overload]
    assert [event["summary"] for event in found] == [
        "Kinderspelletjes",
        "Finale kampioenschap bommetje en stormbaan",
        "Aquarobics",
        "Aquadrums",
        "Trimzwemmen",
    ]

    await move_to(hass, freezer, "2026-12-25T11:00:00+01:00")
    opened = get("binary_sensor", f"{MAIN}_open")
    assert opened.state == STATE_OFF
    assert opened.attributes["next_opening"] == datetime.fromisoformat("2026-12-27T10:00:00+01:00")
    assert get("sensor", f"{MAIN}_slots_today").state == "0"
    assert get("sensor", f"{MAIN}_slots_today").attributes["adjusted"] is True


async def test_side_page_failure_keeps_last_result(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
    page_html: str,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A side page that fails keeps its last data, is logged once and recovers."""
    prices = entity_id(hass, entry, "sensor", "centre_prices")
    opened = entity_id(hass, entry, "binary_sensor", f"{MAIN}_open")

    for _ in range(2):
        aioclient_mock.clear_requests()
        aioclient_mock.get(PAGE_URL, text=page_html)
        aioclient_mock.get(OVERVIEW_URL, exc=ClientError("down"))
        aioclient_mock.get(ACTIVITIES_URL, text="<html><body>Leeg</body></html>")
        aioclient_mock.get(PRICES_URL, status=500)
        freezer.tick(SCAN_INTERVAL + timedelta(seconds=1))
        async_fire_time_changed(hass, dt_util.utcnow())
        await hass.async_block_till_done()

    assert hass.states.get(prices).state == "34"  # type: ignore[union-attr]
    assert hass.states.get(opened).state != STATE_UNAVAILABLE  # type: ignore[union-attr]
    assert len(entry.runtime_data.data.activities) == 7
    assert len(entry.runtime_data.data.programmes) == 1
    assert caplog.text.count("Could not read the prices page") == 1
    assert caplog.text.count("Could not read the activities page") == 1
    assert caplog.text.count("Could not read the programmes page") == 1

    aioclient_mock.clear_requests()
    mock_side_pages(aioclient_mock, overview="<html><body>Geen vakantie</body></html>")
    aioclient_mock.get(PAGE_URL, text=page_html)
    with caplog.at_level("INFO"):
        freezer.tick(SCAN_INTERVAL + timedelta(seconds=1))
        async_fire_time_changed(hass, dt_util.utcnow())
        await hass.async_block_till_done()
    assert "The prices page is read again" in caplog.text
    assert entry.runtime_data.data.programmes == ()


async def test_setup_without_side_pages(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, page_html: str
) -> None:
    """The integration sets up with opening hours alone when the rest is down."""
    aioclient_mock.get(PAGE_URL, text=page_html)
    for url in (OVERVIEW_URL, ACTIVITIES_URL, PRICES_URL):
        aioclient_mock.get(url, status=503)
    config_entry = MockConfigEntry(domain=DOMAIN, title=ENTRY_TITLE, data={})
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    prices = hass.states.get(entity_id(hass, config_entry, "sensor", "centre_prices"))
    assert prices is not None
    assert prices.state == "0"
    upcoming = hass.states.get(entity_id(hass, config_entry, "sensor", "centre_next_activity"))
    assert upcoming is not None
    assert upcoming.state == STATE_UNKNOWN
