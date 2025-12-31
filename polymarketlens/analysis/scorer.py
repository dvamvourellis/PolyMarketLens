"""Scoring system for ranking market opportunities.

Markets that pass hard filters are scored based on various
factors to prioritize which ones to analyze with LLM.
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

from polymarketlens.markets.models import Market, OrderBook


@dataclass
class ScoringWeights:
    """Weights for different scoring factors."""

    # Liquidity score weight (higher liquidity = can trade more)
    liquidity: float = 0.20

    # Price uncertainty weight (prices near 50% = more opportunity)
    price_uncertainty: float = 0.25

    # Time value weight (sweet spot timing)
    time_value: float = 0.15

    # Spread score weight (tighter spread = lower cost)
    spread: float = 0.15

    # Volume/activity weight (active markets are more efficient)
    activity: float = 0.10

    # Category bonus weight (politics/sports preferred)
    category_bonus: float = 0.15


@dataclass
class ScoreBreakdown:
    """Detailed breakdown of a market's score."""

    # Individual component scores (0-1 scale)
    liquidity_score: float = 0.0
    price_uncertainty_score: float = 0.0
    time_value_score: float = 0.0
    spread_score: float = 0.0
    activity_score: float = 0.0
    category_bonus_score: float = 0.0

    # Final weighted score
    total_score: float = 0.0

    # Additional context
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, float]:
        """Convert to dictionary."""
        return {
            "liquidity": self.liquidity_score,
            "price_uncertainty": self.price_uncertainty_score,
            "time_value": self.time_value_score,
            "spread": self.spread_score,
            "activity": self.activity_score,
            "category_bonus": self.category_bonus_score,
            "total": self.total_score,
        }


@dataclass
class ScoredMarket:
    """A market with its score and breakdown."""

    market: Market
    score: float
    breakdown: ScoreBreakdown
    event_title: str = ""
    tags: list[str] = field(default_factory=list)

    def __repr__(self) -> str:
        return f"ScoredMarket(score={self.score:.3f}, market={self.market.question[:50]}...)"


class MarketScorer:
    """Scores markets based on multiple factors."""

    # Category keywords for bonus scoring
    PREFERRED_CATEGORIES = {
        'politics': ['politics', 'election', 'president', 'congress', 'senate', 'governor', 'vote'],
        'economics': ['fed', 'interest rate', 'inflation', 'gdp', 'economy', 'recession'],
        'sports': ['super bowl', 'championship', 'playoff', 'finals', 'world series', 'world cup'],
        'entertainment': ['oscar', 'emmy', 'grammy', 'box office', 'award'],
        'geopolitics': ['war', 'ukraine', 'russia', 'china', 'treaty', 'sanction'],
    }

    def __init__(self, weights: Optional[ScoringWeights] = None):
        """Initialize scorer with weights.

        Args:
            weights: Scoring weights. Uses defaults if not provided.
        """
        self.weights = weights or ScoringWeights()

    def score(
        self,
        market: Market,
        event_title: str = "",
        tags: Optional[list[str]] = None,
        order_book: Optional[OrderBook] = None,
    ) -> ScoredMarket:
        """Score a single market.

        Args:
            market: The market to score.
            event_title: Parent event title.
            tags: Event tags/categories.
            order_book: Optional order book data for spread scoring.

        Returns:
            ScoredMarket with score and breakdown.
        """
        tags = tags or []
        breakdown = ScoreBreakdown()

        # 1. Liquidity score (log scale, caps at $1M)
        breakdown.liquidity_score = self._score_liquidity(market.liquidity)

        # 2. Price uncertainty score (closer to 50% = higher score)
        breakdown.price_uncertainty_score = self._score_price_uncertainty(market.yes_price)

        # 3. Time value score (sweet spot: 7-60 days)
        breakdown.time_value_score = self._score_time_value(market.end_date)

        # 4. Spread score (tighter = better)
        breakdown.spread_score = self._score_spread(order_book)

        # 5. Activity score (volume relative to liquidity)
        breakdown.activity_score = self._score_activity(market.volume, market.liquidity)

        # 6. Category bonus
        breakdown.category_bonus_score = self._score_category(
            market.question, event_title, tags
        )

        # Calculate weighted total
        breakdown.total_score = (
            breakdown.liquidity_score * self.weights.liquidity +
            breakdown.price_uncertainty_score * self.weights.price_uncertainty +
            breakdown.time_value_score * self.weights.time_value +
            breakdown.spread_score * self.weights.spread +
            breakdown.activity_score * self.weights.activity +
            breakdown.category_bonus_score * self.weights.category_bonus
        )

        # Add notes
        self._add_notes(breakdown, market, order_book)

        return ScoredMarket(
            market=market,
            score=breakdown.total_score,
            breakdown=breakdown,
            event_title=event_title,
            tags=tags,
        )

    def _score_liquidity(self, liquidity: float) -> float:
        """Score liquidity on 0-1 scale.

        Uses log scale: $10K=0.5, $100K=0.75, $1M+=1.0
        """
        if liquidity <= 0:
            return 0.0

        import math
        # Log scale from $1K to $1M
        min_liq = 1_000
        max_liq = 1_000_000

        if liquidity >= max_liq:
            return 1.0

        log_score = (math.log10(liquidity) - math.log10(min_liq)) / (
            math.log10(max_liq) - math.log10(min_liq)
        )
        return max(0.0, min(1.0, log_score))

    def _score_price_uncertainty(self, yes_price: Optional[float]) -> float:
        """Score price uncertainty on 0-1 scale.

        Prices near 50% score highest (most uncertain).
        Prices near 0% or 100% score lowest (already decided).
        """
        if yes_price is None:
            return 0.5  # Unknown = medium score

        # Distance from 50%
        distance_from_middle = abs(yes_price - 0.5)

        # Score: 0 at edges (0% or 100%), 1 at 50%
        # But we also don't want extreme values, so cap at 15-85%
        if yes_price < 0.15 or yes_price > 0.85:
            return 0.2  # Low score for nearly decided markets

        # Linear scale: 50% = 1.0, 15%/85% = 0.5
        score = 1.0 - (distance_from_middle / 0.35) * 0.5
        return max(0.2, min(1.0, score))

    def _score_time_value(self, end_date: Optional[datetime]) -> float:
        """Score time to resolution on 0-1 scale.

        Sweet spot: 7-60 days (time to research, not too far out)
        """
        if end_date is None:
            return 0.5  # No end date = medium score

        now = datetime.now(timezone.utc)
        end = end_date
        if end.tzinfo is None:
            end = end.replace(tzinfo=timezone.utc)

        days_remaining = (end - now).total_seconds() / 86400

        if days_remaining < 1:
            return 0.2  # Too soon
        elif days_remaining < 7:
            return 0.5  # Okay but tight
        elif days_remaining <= 60:
            return 1.0  # Sweet spot
        elif days_remaining <= 180:
            return 0.7  # Still good
        elif days_remaining <= 365:
            return 0.5  # Far out
        else:
            return 0.3  # Very far out

    def _score_spread(self, order_book: Optional[OrderBook]) -> float:
        """Score bid-ask spread on 0-1 scale.

        Tighter spread = higher score (lower transaction cost).
        """
        if order_book is None or order_book.spread is None:
            return 0.5  # Unknown = medium score

        spread = order_book.spread

        # Score based on spread percentage
        # 0% spread = 1.0, 5% spread = 0.5, 10%+ spread = 0.0
        if spread <= 0.01:
            return 1.0
        elif spread <= 0.02:
            return 0.9
        elif spread <= 0.03:
            return 0.8
        elif spread <= 0.05:
            return 0.6
        elif spread <= 0.10:
            return 0.4
        else:
            return 0.2

    def _score_activity(self, volume: float, liquidity: float) -> float:
        """Score market activity on 0-1 scale.

        Higher volume relative to liquidity = more active market.
        """
        if liquidity <= 0:
            return 0.0

        # Volume/liquidity ratio (turnover)
        turnover = volume / liquidity

        # Score: 0x = 0.3, 1x = 0.6, 5x+ = 1.0
        if turnover < 0.1:
            return 0.3
        elif turnover < 1:
            return 0.3 + (turnover * 0.3)
        elif turnover < 5:
            return 0.6 + ((turnover - 1) / 4) * 0.3
        else:
            return 0.9 + min(0.1, (turnover - 5) / 50)

    def _score_category(
        self,
        question: str,
        event_title: str,
        tags: list[str],
    ) -> float:
        """Score category preference on 0-1 scale.

        Preferred categories (politics, sports, etc.) score higher.
        """
        text = f"{question} {event_title} {' '.join(tags)}".lower()

        # Check each preferred category
        matches = 0
        for category, keywords in self.PREFERRED_CATEGORIES.items():
            if any(kw in text for kw in keywords):
                matches += 1

        # Score based on matches
        if matches == 0:
            return 0.5  # Neutral
        elif matches == 1:
            return 0.7
        elif matches == 2:
            return 0.85
        else:
            return 1.0

    def _add_notes(
        self,
        breakdown: ScoreBreakdown,
        market: Market,
        order_book: Optional[OrderBook],
    ) -> None:
        """Add contextual notes to the breakdown."""
        notes = []

        # Liquidity notes
        if market.liquidity >= 100_000:
            notes.append("High liquidity (>$100K)")
        elif market.liquidity >= 50_000:
            notes.append("Good liquidity ($50K-$100K)")

        # Price notes
        if market.yes_price:
            if 0.4 <= market.yes_price <= 0.6:
                notes.append("Highly uncertain (40-60%)")
            elif market.yes_price < 0.1 or market.yes_price > 0.9:
                notes.append("Near-certain outcome")

        # Spread notes
        if order_book and order_book.spread:
            if order_book.spread > 0.05:
                notes.append("Wide spread (>5%) - high transaction cost")
            elif order_book.spread < 0.02:
                notes.append("Tight spread (<2%)")

        # Time notes
        if market.end_date:
            now = datetime.now(timezone.utc)
            end = market.end_date.replace(tzinfo=timezone.utc) if market.end_date.tzinfo is None else market.end_date
            days = (end - now).days
            if 7 <= days <= 60:
                notes.append(f"Optimal timing ({days} days)")

        breakdown.notes = notes

    def score_many(
        self,
        markets: list[Market],
        event_data: Optional[dict[str, tuple[str, list[str]]]] = None,
        order_books: Optional[dict[str, OrderBook]] = None,
    ) -> list[ScoredMarket]:
        """Score multiple markets and return sorted by score.

        Args:
            markets: List of markets to score.
            event_data: Dict mapping market.id to (event_title, tags).
            order_books: Dict mapping token_id to OrderBook.

        Returns:
            List of ScoredMarket sorted by score (highest first).
        """
        event_data = event_data or {}
        order_books = order_books or {}
        scored = []

        for market in markets:
            event_title, tags = event_data.get(market.id, ("", []))
            order_book = order_books.get(market.yes_token_id) if market.yes_token_id else None

            scored_market = self.score(
                market=market,
                event_title=event_title,
                tags=tags,
                order_book=order_book,
            )
            scored.append(scored_market)

        # Sort by score descending
        scored.sort(key=lambda x: x.score, reverse=True)
        return scored
