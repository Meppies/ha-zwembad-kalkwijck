"""HTTP client for the opening hours page."""

from aiohttp import ClientError, ClientSession, ClientTimeout

from .const import PAGE_URL, REQUEST_TIMEOUT


class KalkwijckConnectionError(Exception):
    """The page could not be fetched."""


class KalkwijckClient:
    """Fetch the page with the session Home Assistant provides."""

    def __init__(self, session: ClientSession) -> None:
        self._session = session

    async def async_fetch(self, url: str = PAGE_URL) -> str:
        """Return the HTML of a page; the opening hours page by default."""
        try:
            async with self._session.get(
                url, timeout=ClientTimeout(total=REQUEST_TIMEOUT)
            ) as response:
                response.raise_for_status()
                return await response.text()
        except (ClientError, TimeoutError) as err:
            raise KalkwijckConnectionError(str(err) or type(err).__name__) from err
