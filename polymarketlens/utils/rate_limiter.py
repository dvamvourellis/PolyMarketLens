"""Rate limiting utilities using token bucket algorithm."""

import asyncio
import time
from typing import Optional


class RateLimiter:
    """Token bucket rate limiter for API requests.

    Allows bursts up to the bucket capacity while maintaining
    an average rate over time.
    """

    def __init__(
        self,
        rate: float,
        capacity: Optional[float] = None,
    ):
        """Initialize rate limiter.

        Args:
            rate: Tokens per second (requests allowed per second)
            capacity: Maximum bucket capacity. Defaults to rate (1 second of tokens).
        """
        self.rate = rate
        self.capacity = capacity if capacity is not None else rate
        self.tokens = self.capacity
        self.last_update = time.monotonic()
        self._lock = asyncio.Lock()

    def _refill(self) -> None:
        """Refill tokens based on elapsed time."""
        now = time.monotonic()
        elapsed = now - self.last_update
        self.tokens = min(self.capacity, self.tokens + elapsed * self.rate)
        self.last_update = now

    async def acquire(self, tokens: float = 1.0) -> None:
        """Acquire tokens, waiting if necessary.

        Args:
            tokens: Number of tokens to acquire (default 1).
        """
        async with self._lock:
            self._refill()

            if self.tokens >= tokens:
                self.tokens -= tokens
                return

            # Calculate wait time
            deficit = tokens - self.tokens
            wait_time = deficit / self.rate

            # Wait and then acquire
            await asyncio.sleep(wait_time)
            self._refill()
            self.tokens -= tokens

    def acquire_sync(self, tokens: float = 1.0) -> None:
        """Synchronous version of acquire.

        Args:
            tokens: Number of tokens to acquire (default 1).
        """
        self._refill()

        if self.tokens >= tokens:
            self.tokens -= tokens
            return

        # Calculate wait time
        deficit = tokens - self.tokens
        wait_time = deficit / self.rate

        # Wait and then acquire
        time.sleep(wait_time)
        self._refill()
        self.tokens -= tokens

    def try_acquire(self, tokens: float = 1.0) -> bool:
        """Try to acquire tokens without waiting.

        Args:
            tokens: Number of tokens to acquire (default 1).

        Returns:
            True if tokens were acquired, False otherwise.
        """
        self._refill()

        if self.tokens >= tokens:
            self.tokens -= tokens
            return True
        return False

    @property
    def available_tokens(self) -> float:
        """Get current available tokens."""
        self._refill()
        return self.tokens


class MultiRateLimiter:
    """Manages multiple rate limiters by name."""

    def __init__(self):
        self._limiters: dict[str, RateLimiter] = {}

    def add_limiter(
        self,
        name: str,
        rate: float,
        capacity: Optional[float] = None,
    ) -> None:
        """Add a rate limiter.

        Args:
            name: Limiter identifier
            rate: Tokens per second
            capacity: Maximum bucket capacity
        """
        self._limiters[name] = RateLimiter(rate, capacity)

    def get_limiter(self, name: str) -> Optional[RateLimiter]:
        """Get a rate limiter by name."""
        return self._limiters.get(name)

    async def acquire(self, name: str, tokens: float = 1.0) -> None:
        """Acquire tokens from a named limiter.

        Args:
            name: Limiter identifier
            tokens: Number of tokens to acquire
        """
        limiter = self._limiters.get(name)
        if limiter:
            await limiter.acquire(tokens)
