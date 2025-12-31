"""Client for the Polymarket CLOB (Central Limit Order Book) API.

The CLOB API provides order book data, prices, and spreads.
Base URL: https://clob.polymarket.com
"""

from typing import Any, Literal, Optional

import httpx

from polymarketlens.config import Settings, get_settings
from polymarketlens.markets.models import OrderBook, OrderBookLevel, Price, Spread
from polymarketlens.utils.rate_limiter import RateLimiter


class CLOBClient:
    """Client for the Polymarket CLOB API.

    Provides access to order books, prices, spreads, and midpoints.
    """

    def __init__(self, settings: Optional[Settings] = None):
        """Initialize CLOB client.

        Args:
            settings: Application settings. Uses default if not provided.
        """
        self.settings = settings or get_settings()
        self.base_url = self.settings.clob_api_base_url.rstrip("/")
        self.rate_limiter = RateLimiter(rate=self.settings.clob_api_rate_limit)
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

    async def __aenter__(self) -> "CLOBClient":
        return self

    async def __aexit__(self, *args: Any) -> None:
        await self.close()

    async def _request(
        self,
        method: str,
        path: str,
        params: Optional[dict[str, Any]] = None,
        json: Optional[dict[str, Any]] = None,
    ) -> Any:
        """Make an API request with rate limiting.

        Args:
            method: HTTP method
            path: API path
            params: Query parameters
            json: JSON body for POST requests

        Returns:
            JSON response data
        """
        await self.rate_limiter.acquire()
        client = await self._get_client()

        response = await client.request(method, path, params=params, json=json)
        response.raise_for_status()
        return response.json()

    async def get_order_book(self, token_id: str) -> Optional[OrderBook]:
        """Get the order book for a token.

        Args:
            token_id: The CLOB token ID (YES or NO token)

        Returns:
            OrderBook with bids and asks, or None if not found
        """
        try:
            data = await self._request("GET", "/book", params={"token_id": token_id})

            # Parse bids and asks
            bids = [
                OrderBookLevel(price=float(item["price"]), size=float(item["size"]))
                for item in data.get("bids", [])
            ]
            asks = [
                OrderBookLevel(price=float(item["price"]), size=float(item["size"]))
                for item in data.get("asks", [])
            ]

            return OrderBook(
                asset_id=token_id,
                bids=bids,
                asks=asks,
                market=data.get("market", ""),
                hash=data.get("hash", ""),
            )
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                return None
            raise

    async def get_order_books(self, token_ids: list[str]) -> dict[str, OrderBook]:
        """Get order books for multiple tokens.

        Args:
            token_ids: List of CLOB token IDs

        Returns:
            Dictionary mapping token_id to OrderBook
        """
        try:
            data = await self._request(
                "POST",
                "/books",
                json={"token_ids": token_ids},
            )

            result: dict[str, OrderBook] = {}

            for token_id, book_data in data.items():
                bids = [
                    OrderBookLevel(price=float(item["price"]), size=float(item["size"]))
                    for item in book_data.get("bids", [])
                ]
                asks = [
                    OrderBookLevel(price=float(item["price"]), size=float(item["size"]))
                    for item in book_data.get("asks", [])
                ]

                result[token_id] = OrderBook(
                    asset_id=token_id,
                    bids=bids,
                    asks=asks,
                    market=book_data.get("market", ""),
                    hash=book_data.get("hash", ""),
                )

            return result
        except httpx.HTTPStatusError:
            return {}

    async def get_price(
        self,
        token_id: str,
        side: Literal["buy", "sell"] = "buy",
    ) -> Optional[Price]:
        """Get the market price for a token.

        Args:
            token_id: The CLOB token ID
            side: "buy" or "sell"

        Returns:
            Price information or None if not available
        """
        try:
            data = await self._request(
                "GET",
                "/price",
                params={"token_id": token_id, "side": side},
            )

            return Price(
                token_id=token_id,
                price=float(data.get("price", 0)),
                side=side,
            )
        except (httpx.HTTPStatusError, ValueError, KeyError):
            return None

    async def get_prices(
        self,
        token_ids: list[str],
        side: Literal["buy", "sell"] = "buy",
    ) -> dict[str, Price]:
        """Get prices for multiple tokens.

        Args:
            token_ids: List of CLOB token IDs
            side: "buy" or "sell"

        Returns:
            Dictionary mapping token_id to Price
        """
        try:
            # Build query params
            params: dict[str, Any] = {"side": side}
            # Add each token_id as a separate param
            for i, token_id in enumerate(token_ids):
                params[f"token_ids[{i}]"] = token_id

            data = await self._request("GET", "/prices", params=params)

            result: dict[str, Price] = {}
            if isinstance(data, dict):
                for token_id, price_val in data.items():
                    try:
                        result[token_id] = Price(
                            token_id=token_id,
                            price=float(price_val),
                            side=side,
                        )
                    except (ValueError, TypeError):
                        pass

            return result
        except httpx.HTTPStatusError:
            return {}

    async def get_midpoint(self, token_id: str) -> Optional[float]:
        """Get the midpoint price for a token.

        Args:
            token_id: The CLOB token ID

        Returns:
            Midpoint price (0-1) or None if not available
        """
        try:
            data = await self._request(
                "GET",
                "/midpoint",
                params={"token_id": token_id},
            )

            return float(data.get("mid", 0))
        except (httpx.HTTPStatusError, ValueError, KeyError):
            return None

    async def get_spreads(self, token_ids: list[str]) -> dict[str, Spread]:
        """Get bid-ask spreads for multiple tokens.

        Args:
            token_ids: List of CLOB token IDs

        Returns:
            Dictionary mapping token_id to Spread
        """
        try:
            data = await self._request(
                "POST",
                "/spreads",
                json={"token_ids": token_ids},
            )

            result: dict[str, Spread] = {}
            if isinstance(data, dict):
                for token_id, spread_data in data.items():
                    bid = spread_data.get("bid")
                    ask = spread_data.get("ask")

                    result[token_id] = Spread(
                        token_id=token_id,
                        bid=float(bid) if bid is not None else None,
                        ask=float(ask) if ask is not None else None,
                    )

            return result
        except httpx.HTTPStatusError:
            return {}

    async def get_price_history(
        self,
        token_id: str,
        start_ts: Optional[int] = None,
        end_ts: Optional[int] = None,
        interval: str = "1h",
        fidelity: int = 60,
    ) -> list[dict[str, Any]]:
        """Get historical price data for a token.

        Args:
            token_id: The CLOB token ID
            start_ts: Start timestamp (Unix seconds)
            end_ts: End timestamp (Unix seconds)
            interval: Time interval (e.g., "1h", "1d")
            fidelity: Data point frequency in minutes

        Returns:
            List of price history data points
        """
        params: dict[str, Any] = {
            "market": token_id,
            "interval": interval,
            "fidelity": fidelity,
        }

        if start_ts:
            params["startTs"] = start_ts
        if end_ts:
            params["endTs"] = end_ts

        try:
            data = await self._request("GET", "/prices-history", params=params)
            if isinstance(data, dict) and "history" in data:
                return data["history"]
            return data if isinstance(data, list) else []
        except httpx.HTTPStatusError:
            return []
