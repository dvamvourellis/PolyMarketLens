# PolyMarketLens

A Python tool to identify mispriced betting opportunities on Polymarket.

## Project Overview

PolyMarketLens fetches live market data from Polymarket, gathers news from multiple sources, and uses a combination of rule-based filters and LLM analysis to estimate true probabilities and flag potential mispricings.

## Architecture

```
polymarketlens/
├── config.py           # Settings via pydantic-settings
├── markets/            # Polymarket API clients
│   ├── gamma_client.py # Events, markets, tags (gamma-api.polymarket.com)
│   ├── clob_client.py  # Prices, order books (clob.polymarket.com)
│   └── models.py       # Pydantic data models
├── news/               # News aggregation
│   ├── base.py         # Abstract NewsSource interface
│   ├── newsapi.py      # NewsAPI.org integration
│   ├── rss.py          # RSS feed parser
│   ├── scraper.py      # Web scraping
│   └── llm_search.py   # LLM-powered research
├── analysis/           # Opportunity detection
│   ├── filters.py      # Rule-based filters
│   ├── llm_analyzer.py # LLM probability estimation
│   └── scorer.py       # Opportunity scoring
├── core/               # Pipeline orchestration
│   ├── opportunity.py  # Opportunity dataclass
│   └── pipeline.py     # Main scan pipeline
├── utils/
│   └── rate_limiter.py # API rate limiting
└── cli.py              # Typer CLI
```

## Key APIs

### Gamma API (`https://gamma-api.polymarket.com`)
- `GET /events` - List events with pagination
- `GET /markets` - List markets
- `GET /events/slug/{slug}` - Get event by slug
- `GET /tags` - Get market categories

### CLOB API (`https://clob.polymarket.com`)
- `GET /book?token_id={id}` - Order book
- `GET /price?token_id={id}&side=buy` - Market price
- `GET /midpoint?token_id={id}` - Midpoint price
- `POST /spreads` - Bid-ask spreads

## Environment Setup

This project uses a **conda environment** named `polymarketlens` with Python 3.11.

```bash
# Activate the conda environment (REQUIRED before running any scripts)
conda activate polymarketlens

# Or from any shell:
source /opt/anaconda3/etc/profile.d/conda.sh && conda activate polymarketlens
```

## Development

```bash
# First time setup (already done):
conda create -n polymarketlens python=3.11 -y
conda activate polymarketlens
pip install -e ".[dev]"

# Copy and configure environment variables
cp .env.example .env

# Run scripts (always activate conda first!)
conda activate polymarketlens
python test_api.py

# Run CLI (once implemented)
polymarketlens scan
polymarketlens markets
polymarketlens analyze <slug>
```

## Required API Keys

- `ANTHROPIC_API_KEY` - For LLM analysis
- `NEWSAPI_KEY` - For news aggregation

## Code Patterns

- **HTTP Client**: Use `httpx` with async support
- **Data Models**: Pydantic v2 with `Field(alias=...)` for API response mapping
- **Rate Limiting**: Token bucket via `utils/rate_limiter.py`
- **CLI**: Typer with Rich for output formatting
- **Settings**: pydantic-settings loading from `.env`
