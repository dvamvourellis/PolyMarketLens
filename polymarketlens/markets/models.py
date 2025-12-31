"""Data models for Polymarket markets and events."""

import json
from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field, field_validator


def _parse_json_list(v: Any) -> list[str]:
    """Parse a JSON string to a list, or return the list if already parsed."""
    if v is None:
        return []
    if isinstance(v, list):
        return v
    if isinstance(v, str):
        try:
            parsed = json.loads(v)
            if isinstance(parsed, list):
                return parsed
        except json.JSONDecodeError:
            pass
    return []


class Tag(BaseModel):
    """Market tag/category."""

    id: str
    slug: str
    label: str


class Market(BaseModel):
    """A prediction market on Polymarket.

    Each market represents a single binary outcome (YES/NO).
    Markets are grouped into events.
    """

    id: str
    question: str
    description: str = ""
    condition_id: str = Field(default="", alias="conditionId")
    slug: str = ""

    # Token IDs for trading
    # clob_token_ids is a list like ["token_yes_id", "token_no_id"]
    clob_token_ids: list[str] = Field(default_factory=list, alias="clobTokenIds")

    # Outcomes (usually ["Yes", "No"])
    outcomes: list[str] = Field(default_factory=list)
    outcome_prices: list[str] = Field(default_factory=list, alias="outcomePrices")

    # Market state
    active: bool = True
    closed: bool = False
    archived: bool = False
    accepting_orders: bool = Field(default=True, alias="acceptingOrders")

    # Liquidity and volume
    liquidity: float = 0.0
    volume: float = 0.0
    volume_24h: float = Field(default=0.0, alias="volume24hr")

    # Timestamps
    end_date: Optional[datetime] = Field(default=None, alias="endDate")
    created_at: Optional[datetime] = Field(default=None, alias="createdAt")

    # Event reference
    event_slug: str = Field(default="", alias="eventSlug")

    class Config:
        populate_by_name = True

    @field_validator("clob_token_ids", "outcomes", "outcome_prices", mode="before")
    @classmethod
    def parse_json_lists(cls, v: Any) -> list[str]:
        """Parse JSON strings to lists."""
        return _parse_json_list(v)

    @property
    def yes_token_id(self) -> Optional[str]:
        """Get the token ID for the YES outcome."""
        if self.clob_token_ids and len(self.clob_token_ids) > 0:
            return self.clob_token_ids[0]
        return None

    @property
    def no_token_id(self) -> Optional[str]:
        """Get the token ID for the NO outcome."""
        if self.clob_token_ids and len(self.clob_token_ids) > 1:
            return self.clob_token_ids[1]
        return None

    @property
    def yes_price(self) -> Optional[float]:
        """Get the current YES price (0-1)."""
        if self.outcome_prices and len(self.outcome_prices) > 0:
            try:
                return float(self.outcome_prices[0])
            except (ValueError, TypeError):
                return None
        return None

    @property
    def no_price(self) -> Optional[float]:
        """Get the current NO price (0-1)."""
        if self.outcome_prices and len(self.outcome_prices) > 1:
            try:
                return float(self.outcome_prices[1])
            except (ValueError, TypeError):
                return None
        return None


class Event(BaseModel):
    """An event on Polymarket containing one or more markets.

    Events group related markets together (e.g., "2024 Presidential Election"
    might contain markets for each candidate).
    """

    id: str
    title: str
    slug: str
    description: str = ""

    # State
    active: bool = True
    closed: bool = False
    archived: bool = False

    # Liquidity and volume
    liquidity: float = 0.0
    volume: float = 0.0
    volume_24h: float = Field(default=0.0, alias="volume24hr")

    # Timestamps
    start_date: Optional[datetime] = Field(default=None, alias="startDate")
    end_date: Optional[datetime] = Field(default=None, alias="endDate")
    created_at: Optional[datetime] = Field(default=None, alias="createdAt")

    # Markets within this event
    markets: list[Market] = Field(default_factory=list)

    # Tags/categories
    tags: list[Tag] = Field(default_factory=list)

    class Config:
        populate_by_name = True


class OrderBookLevel(BaseModel):
    """A single price level in the order book."""

    price: float = Field(description="Price level (0-1)")
    size: float = Field(description="Size at this price level")


class OrderBook(BaseModel):
    """Order book for a market token."""

    token_id: str = Field(alias="asset_id")
    timestamp: Optional[datetime] = None

    # Bids (buy orders) and asks (sell orders)
    bids: list[OrderBookLevel] = Field(default_factory=list)
    asks: list[OrderBookLevel] = Field(default_factory=list)

    # Market hash for the condition
    market: str = ""
    hash: str = ""

    class Config:
        populate_by_name = True

    @property
    def best_bid(self) -> Optional[float]:
        """Get the best (highest) bid price."""
        if self.bids:
            return max(level.price for level in self.bids)
        return None

    @property
    def best_ask(self) -> Optional[float]:
        """Get the best (lowest) ask price."""
        if self.asks:
            return min(level.price for level in self.asks)
        return None

    @property
    def spread(self) -> Optional[float]:
        """Get the bid-ask spread."""
        if self.best_bid is not None and self.best_ask is not None:
            return self.best_ask - self.best_bid
        return None

    @property
    def midpoint(self) -> Optional[float]:
        """Get the midpoint price."""
        if self.best_bid is not None and self.best_ask is not None:
            return (self.best_bid + self.best_ask) / 2
        return None

    @property
    def total_bid_liquidity(self) -> float:
        """Get total liquidity on the bid side."""
        return sum(level.size for level in self.bids)

    @property
    def total_ask_liquidity(self) -> float:
        """Get total liquidity on the ask side."""
        return sum(level.size for level in self.asks)


class Price(BaseModel):
    """Price information for a market token."""

    token_id: str
    price: float = Field(description="Current price (0-1)")
    side: str = Field(description="Side: 'buy' or 'sell'")
    timestamp: Optional[datetime] = None


class Spread(BaseModel):
    """Bid-ask spread for a market token."""

    token_id: str
    bid: Optional[float] = Field(default=None, description="Best bid price")
    ask: Optional[float] = Field(default=None, description="Best ask price")

    @property
    def spread(self) -> Optional[float]:
        """Get the bid-ask spread."""
        if self.bid is not None and self.ask is not None:
            return self.ask - self.bid
        return None

    @property
    def midpoint(self) -> Optional[float]:
        """Get the midpoint price."""
        if self.bid is not None and self.ask is not None:
            return (self.bid + self.ask) / 2
        return None


class MarketWithOrderBook(BaseModel):
    """Market combined with its order book data."""

    market: Market
    yes_order_book: Optional[OrderBook] = None
    no_order_book: Optional[OrderBook] = None

    @property
    def yes_midpoint(self) -> Optional[float]:
        """Get the midpoint price for YES."""
        if self.yes_order_book:
            return self.yes_order_book.midpoint
        return self.market.yes_price

    @property
    def no_midpoint(self) -> Optional[float]:
        """Get the midpoint price for NO."""
        if self.no_order_book:
            return self.no_order_book.midpoint
        return self.market.no_price

    @property
    def yes_spread(self) -> Optional[float]:
        """Get the bid-ask spread for YES."""
        if self.yes_order_book:
            return self.yes_order_book.spread
        return None

    @property
    def total_liquidity(self) -> float:
        """Get total order book liquidity."""
        total = 0.0
        if self.yes_order_book:
            total += self.yes_order_book.total_bid_liquidity
            total += self.yes_order_book.total_ask_liquidity
        if self.no_order_book:
            total += self.no_order_book.total_bid_liquidity
            total += self.no_order_book.total_ask_liquidity
        return total
