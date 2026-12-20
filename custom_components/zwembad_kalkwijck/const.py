"""Constants for the Zwembad de Kalkwijck integration."""

from datetime import timedelta
from typing import Final
from zoneinfo import ZoneInfo

DOMAIN: Final = "zwembad_kalkwijck"

PAGE_URL: Final = (
    "https://www.midden-groningen.nl/contactgegevens-en-openingstijden-zwembad"
)
BASE_URL: Final = "https://www.midden-groningen.nl"
OVERVIEW_URL: Final = f"{BASE_URL}/zwemmen"
ACTIVITIES_URL: Final = f"{BASE_URL}/activiteiten-zwembad"
PRICES_URL: Final = f"{BASE_URL}/prijzen-en-abonnementen-zwembad"
MAX_PROGRAMMES: Final = 3
ENTRY_TITLE: Final = "Zwembad de Kalkwijck"
CENTRE_KEY: Final = "centre"
CENTRE_NAME: Final = "Sportcentrum de Kalkwijck"
MANUFACTURER: Final = "Gemeente Midden-Groningen"

# The page lists wall-clock times in Hoogezand, whatever zone Home Assistant uses.
POOL_TZ: Final = ZoneInfo("Europe/Amsterdam")

SCAN_INTERVAL: Final = timedelta(hours=6)
REQUEST_TIMEOUT: Final = 30

ISSUE_LAYOUT_CHANGED: Final = "layout_changed"
MINUTES_PER_DAY: Final = 24 * 60
