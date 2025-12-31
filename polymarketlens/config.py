"""Configuration management for PolyMarketLens."""

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # API Keys
    anthropic_api_key: str = Field(default="", description="Anthropic API key for Claude")
    newsapi_key: str = Field(default="", description="NewsAPI key for news aggregation")
    openai_api_key: str = Field(default="", description="OpenAI API key (optional)")

    # Polymarket API URLs
    gamma_api_base_url: str = Field(
        default="https://gamma-api.polymarket.com",
        description="Base URL for Gamma Markets API",
    )
    clob_api_base_url: str = Field(
        default="https://clob.polymarket.com",
        description="Base URL for CLOB API",
    )

    # Rate limiting (requests per second)
    gamma_api_rate_limit: float = Field(
        default=5.0,
        description="Rate limit for Gamma API requests per second",
    )
    clob_api_rate_limit: float = Field(
        default=10.0,
        description="Rate limit for CLOB API requests per second",
    )

    # Analysis settings
    min_liquidity_usd: float = Field(
        default=1000.0,
        description="Minimum liquidity in USD to consider a market",
    )
    min_edge_percent: float = Field(
        default=5.0,
        description="Minimum edge percentage to flag an opportunity",
    )
    llm_model: str = Field(
        default="claude-sonnet-4-20250514",
        description="LLM model to use for analysis",
    )
    llm_provider: Literal["anthropic", "openai"] = Field(
        default="anthropic",
        description="LLM provider to use",
    )

    # HTTP client settings
    http_timeout: float = Field(
        default=30.0,
        description="HTTP request timeout in seconds",
    )
    http_max_retries: int = Field(
        default=3,
        description="Maximum number of retries for failed requests",
    )


@lru_cache
def get_settings() -> Settings:
    """Get cached application settings."""
    return Settings()
