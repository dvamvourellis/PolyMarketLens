"""Client for the Polymarket Gamma API.

The Gamma API provides market metadata, events, and categorization.
Base URL: https://gamma-api.polymarket.com
"""

from typing import Any, Optional

import httpx

from polymarketlens.config import Settings, get_settings
from polymarketlens.markets.models import Event, Market, Tag
from polymarketlens.utils.rate_limiter import RateLimiter


class GammaClient:
    """Client for the Polymarket Gamma API.

    Provides access to events, markets, and tags.
    """

    def __init__(self, settings: Optional[Settings] = None):
        """Initialize Gamma client.

        Args:
            settings: Application settings. Uses default if not provided.
        """
        self.settings = settings or get_settings()
        self.base_url = self.settings.gamma_api_base_url.rstrip("/")
        self.rate_limiter = RateLimiter(rate=self.settings.gamma_api_rate_limit)
        self._client: Optional[httpx.AsyncClient] = None

    async def _get_client(self) -> httpx.AsyncClient:
        """Get or create HTTP client."""
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                base_url=self.base_url,
                timeout=self.settings.http_timeout,
                headers={"Accept": "application/json"},
            )
        return self._client

    async def close(self) -> None:
        """Close the HTTP client."""
        if self._client and not self._client.is_closed:
            await self._client.aclose()
            self._client = None

    async def __aenter__(self) -> "GammaClient":
        return self

    async def __aexit__(self, *args: Any) -> None:
        await self.close()

    async def _request(
        self,
        method: str,
        path: str,
        params: Optional[dict[str, Any]] = None,
    ) -> Any:
        """Make an API request with rate limiting.

        Args:
            method: HTTP method
            path: API path
            params: Query parameters

        Returns:
            JSON response data
        """
        await self.rate_limiter.acquire()
        client = await self._get_client()

        response = await client.request(method, path, params=params)
        response.raise_for_status()
        return response.json()

    async def get_events(
        self,
        closed: bool = False,
        limit: int = 100,
        offset: int = 0,
        order: str = "id",
        ascending: bool = False,
    ) -> list[Event]:
        """Get a list of events.

        Args:
            closed: Include closed events
            limit: Maximum number of events to return
            offset: Pagination offset
            order: Field to order by
            ascending: Sort ascending if True

        Returns:
            List of events
        """
        params = {
            "closed": str(closed).lower(),
            "limit": limit,
            "offset": offset,
            "order": order,
            "ascending": str(ascending).lower(),
        }

        data = await self._request("GET", "/events", params=params)

        # Response is a list of event dicts
        if isinstance(data, list):
            return [Event.model_validate(item) for item in data]
        return []

    async def get_all_events(
        self,
        closed: bool = False,
        batch_size: int = 100,
        max_events: Optional[int] = None,
    ) -> list[Event]:
        """Get all events with automatic pagination.

        Args:
            closed: Include closed events
            batch_size: Number of events per request
            max_events: Maximum total events to fetch (None for all)

        Returns:
            List of all events
        """
        events: list[Event] = []
        offset = 0

        while True:
            batch = await self.get_events(
                closed=closed,
                limit=batch_size,
                offset=offset,
            )

            if not batch:
                break

            events.extend(batch)
            offset += len(batch)

            if max_events and len(events) >= max_events:
                events = events[:max_events]
                break

            # If we got fewer than requested, we've reached the end
            if len(batch) < batch_size:
                break

        return events

    async def get_event_by_slug(self, slug: str) -> Optional[Event]:
        """Get an event by its slug.

        Args:
            slug: Event slug (from URL)

        Returns:
            Event or None if not found
        """
        try:
            data = await self._request("GET", f"/events/slug/{slug}")
            return Event.model_validate(data)
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                return None
            raise

    async def get_markets(
        self,
        closed: bool = False,
        limit: int = 100,
        offset: int = 0,
    ) -> list[Market]:
        """Get a list of markets.

        Args:
            closed: Include closed markets
            limit: Maximum number of markets to return
            offset: Pagination offset

        Returns:
            List of markets
        """
        params = {
            "closed": str(closed).lower(),
            "limit": limit,
            "offset": offset,
        }

        data = await self._request("GET", "/markets", params=params)

        if isinstance(data, list):
            return [Market.model_validate(item) for item in data]
        return []

    async def get_all_markets(
        self,
        closed: bool = False,
        batch_size: int = 100,
        max_markets: Optional[int] = None,
    ) -> list[Market]:
        """Get all markets with automatic pagination.

        Args:
            closed: Include closed markets
            batch_size: Number of markets per request
            max_markets: Maximum total markets to fetch (None for all)

        Returns:
            List of all markets
        """
        markets: list[Market] = []
        offset = 0

        while True:
            batch = await self.get_markets(
                closed=closed,
                limit=batch_size,
                offset=offset,
            )

            if not batch:
                break

            markets.extend(batch)
            offset += len(batch)

            if max_markets and len(markets) >= max_markets:
                markets = markets[:max_markets]
                break

            if len(batch) < batch_size:
                break

        return markets

    async def get_market_by_slug(self, slug: str) -> Optional[Market]:
        """Get a market by its slug.

        Args:
            slug: Market slug

        Returns:
            Market or None if not found
        """
        try:
            data = await self._request("GET", f"/markets/slug/{slug}")
            return Market.model_validate(data)
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                return None
            raise

    async def get_tags(self) -> list[Tag]:
        """Get all available tags/categories.

        Returns:
            List of tags
        """
        data = await self._request("GET", "/tags")

        if isinstance(data, list):
            return [Tag.model_validate(item) for item in data]
        return []

    async def get_events_by_tag(
        self,
        tag_id: str,
        closed: bool = False,
        limit: int = 100,
        offset: int = 0,
    ) -> list[Event]:
        """Get events filtered by tag.

        Args:
            tag_id: Tag ID to filter by
            closed: Include closed events
            limit: Maximum events to return
            offset: Pagination offset

        Returns:
            List of events with the specified tag
        """
        params = {
            "tag_id": tag_id,
            "closed": str(closed).lower(),
            "limit": limit,
            "offset": offset,
        }

        data = await self._request("GET", "/events", params=params)

        if isinstance(data, list):
            return [Event.model_validate(item) for item in data]
        return []

    async def search_markets(
        self,
        query: str,
        limit: int = 50,
    ) -> list[Market]:
        """Search markets by query string.

        Args:
            query: Search query
            limit: Maximum results to return

        Returns:
            List of matching markets
        """
        params = {
            "q": query,
            "limit": limit,
        }

        try:
            data = await self._request("GET", "/markets", params=params)
            if isinstance(data, list):
                return [Market.model_validate(item) for item in data]
        except httpx.HTTPStatusError:
            pass
        return []
