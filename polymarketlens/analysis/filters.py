"""Hard filters for market selection.

These filters are MUST HAVE criteria - markets that don't pass
are excluded from further analysis.
"""

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from polymarketlens.markets.models import Market


@dataclass
class FilterConfig:
    """Configuration for market filters."""

    # Minimum liquidity in USD
    min_liquidity: float = 10_000

    # Must have CLOB token IDs to be tradeable
    require_clob_tokens: bool = True

    # Market must be active (not closed/archived)
    require_active: bool = True

    # Minimum hours until resolution (time to research)
    min_hours_to_resolution: float = 24  # 1 day

    # Maximum hours until resolution (optional, None = no limit)
    max_hours_to_resolution: Optional[float] = None

    # Exclude crypto markets
    exclude_crypto: bool = True

    # Keywords that indicate crypto markets
    crypto_keywords: tuple[str, ...] = (
        'bitcoin', 'btc', 'ethereum', 'eth', 'solana', 'sol',
        'xrp', 'ripple', 'crypto', 'up or down', 'doge', 'memecoin',
        'dogecoin', 'cardano', 'ada', 'polygon', 'matic', 'avalanche',
        'chainlink', 'uniswap', 'aave', 'binance', 'bnb',
    )


@dataclass
class FilterResult:
    """Result of filtering a market."""

    passed: bool
    market: Market
    rejection_reason: Optional[str] = None

    def __repr__(self) -> str:
        if self.passed:
            return f"FilterResult(passed=True, market={self.market.question[:50]}...)"
        return f"FilterResult(passed=False, reason={self.rejection_reason})"


class MarketFilter:
    """Applies hard filters to markets."""

    def __init__(self, config: Optional[FilterConfig] = None):
        """Initialize with filter configuration.

        Args:
            config: Filter configuration. Uses defaults if not provided.
        """
        self.config = config or FilterConfig()

    def filter(self, market: Market, event_title: str = "") -> FilterResult:
        """Apply all filters to a market.

        Args:
            market: The market to filter.
            event_title: Parent event title (for crypto detection).

        Returns:
            FilterResult indicating pass/fail and reason.
        """
        # Check liquidity
        if market.liquidity < self.config.min_liquidity:
            return FilterResult(
                passed=False,
                market=market,
                rejection_reason=f"Liquidity ${market.liquidity:,.0f} < ${self.config.min_liquidity:,.0f}",
            )

        # Check CLOB tokens
        if self.config.require_clob_tokens:
            if not market.yes_token_id:
                return FilterResult(
                    passed=False,
                    market=market,
                    rejection_reason="No CLOB token IDs (not tradeable)",
                )

        # Check active status
        if self.config.require_active:
            if market.closed or market.archived:
                return FilterResult(
                    passed=False,
                    market=market,
                    rejection_reason="Market is closed or archived",
                )

        # Check time to resolution
        if market.end_date:
            now = datetime.now(timezone.utc)
            end = market.end_date
            if end.tzinfo is None:
                end = end.replace(tzinfo=timezone.utc)

            hours_remaining = (end - now).total_seconds() / 3600

            if hours_remaining < self.config.min_hours_to_resolution:
                return FilterResult(
                    passed=False,
                    market=market,
                    rejection_reason=f"Resolves in {hours_remaining:.1f}h < {self.config.min_hours_to_resolution}h minimum",
                )

            if self.config.max_hours_to_resolution and hours_remaining > self.config.max_hours_to_resolution:
                return FilterResult(
                    passed=False,
                    market=market,
                    rejection_reason=f"Resolves in {hours_remaining:.1f}h > {self.config.max_hours_to_resolution}h maximum",
                )

        # Check crypto exclusion
        if self.config.exclude_crypto:
            if self._is_crypto_market(market, event_title):
                return FilterResult(
                    passed=False,
                    market=market,
                    rejection_reason="Crypto market (excluded)",
                )

        # All filters passed
        return FilterResult(passed=True, market=market)

    def _is_crypto_market(self, market: Market, event_title: str = "") -> bool:
        """Check if a market is crypto-related.

        Args:
            market: The market to check.
            event_title: Parent event title.

        Returns:
            True if crypto-related, False otherwise.
        """
        text_to_check = f"{market.question} {market.description} {event_title}".lower()

        for keyword in self.config.crypto_keywords:
            if keyword in text_to_check:
                return True

        return False

    def filter_many(
        self,
        markets: list[Market],
        event_titles: Optional[dict[str, str]] = None,
    ) -> tuple[list[Market], list[FilterResult]]:
        """Filter multiple markets.

        Args:
            markets: List of markets to filter.
            event_titles: Optional dict mapping market.id to event title.

        Returns:
            Tuple of (passed_markets, all_results).
        """
        event_titles = event_titles or {}
        passed = []
        results = []

        for market in markets:
            event_title = event_titles.get(market.id, "")
            result = self.filter(market, event_title)
            results.append(result)

            if result.passed:
                passed.append(market)

        return passed, results

    def get_rejection_summary(self, results: list[FilterResult]) -> dict[str, int]:
        """Get summary of rejection reasons.

        Args:
            results: List of filter results.

        Returns:
            Dict mapping rejection reason to count.
        """
        summary: dict[str, int] = {}
        for result in results:
            if not result.passed and result.rejection_reason:
                reason = result.rejection_reason
                # Normalize reason to group similar ones
                if "Liquidity" in reason:
                    reason = "Insufficient liquidity"
                elif "minimum" in reason:
                    reason = "Resolves too soon"
                elif "maximum" in reason:
                    reason = "Resolves too far out"
                elif "closed" in reason.lower() or "archived" in reason.lower():
                    reason = "Market closed/archived"
                elif "CLOB" in reason or "token" in reason.lower():
                    reason = "No CLOB tokens"
                elif "Crypto" in reason:
                    reason = "Crypto market (excluded)"

                summary[reason] = summary.get(reason, 0) + 1

        return dict(sorted(summary.items(), key=lambda x: x[1], reverse=True))
