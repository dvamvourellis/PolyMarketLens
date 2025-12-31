"""Explore market data to understand filtering criteria."""

import asyncio
import sys
from collections import Counter
from datetime import datetime, timezone

sys.path.insert(0, ".")

from polymarketlens.markets.gamma_client import GammaClient
from polymarketlens.markets.clob_client import CLOBClient
from polymarketlens.analysis.filters import MarketFilter, FilterConfig
from polymarketlens.analysis.scorer import MarketScorer, ScoringWeights

# Minimum liquidity threshold for initial fetch
MIN_LIQUIDITY = 1000  # $1,000


async def main():
    print("=" * 70)
    print("MARKET EXPLORATION - Filter & Score Pipeline")
    print(f"Initial fetch: markets with liquidity >= ${MIN_LIQUIDITY:,}")
    print("=" * 70)

    async with GammaClient() as gamma:
        # Fetch ALL active events (no limit)
        print("\n[1] Fetching ALL active events (this may take a moment)...")
        events = await gamma.get_all_events(closed=False, max_events=None)
        print(f"Total active events: {len(events)}")

        # Flatten all markets and filter by liquidity
        all_markets_raw = []
        for event in events:
            for market in event.markets:
                market._event = event  # Attach parent event for reference
                all_markets_raw.append(market)

        print(f"Total active markets (raw): {len(all_markets_raw)}")

        # Filter by minimum liquidity
        all_markets = [m for m in all_markets_raw if m.liquidity >= MIN_LIQUIDITY]
        print(f"Markets with >= ${MIN_LIQUIDITY:,} liquidity: {len(all_markets)}")

        # ========================================
        # LIQUIDITY ANALYSIS
        # ========================================
        print("\n" + "=" * 70)
        print("[2] LIQUIDITY DISTRIBUTION")
        print("=" * 70)

        liquidity_buckets = {
            "$0": 0,
            "$1-100": 0,
            "$100-1K": 0,
            "$1K-10K": 0,
            "$10K-100K": 0,
            "$100K-1M": 0,
            "$1M+": 0,
        }

        for m in all_markets:
            liq = m.liquidity
            if liq == 0:
                liquidity_buckets["$0"] += 1
            elif liq < 100:
                liquidity_buckets["$1-100"] += 1
            elif liq < 1000:
                liquidity_buckets["$100-1K"] += 1
            elif liq < 10000:
                liquidity_buckets["$1K-10K"] += 1
            elif liq < 100000:
                liquidity_buckets["$10K-100K"] += 1
            elif liq < 1000000:
                liquidity_buckets["$100K-1M"] += 1
            else:
                liquidity_buckets["$1M+"] += 1

        print("\nLiquidity Distribution:")
        for bucket, count in liquidity_buckets.items():
            pct = count / len(all_markets) * 100
            bar = "█" * int(pct / 2)
            print(f"  {bucket:12} {count:5} ({pct:5.1f}%) {bar}")

        # ========================================
        # PRICE DISTRIBUTION
        # ========================================
        print("\n" + "=" * 70)
        print("[3] PRICE DISTRIBUTION (YES price)")
        print("=" * 70)

        price_buckets = {
            "0-10%": 0,
            "10-20%": 0,
            "20-30%": 0,
            "30-40%": 0,
            "40-50%": 0,
            "50-60%": 0,
            "60-70%": 0,
            "70-80%": 0,
            "80-90%": 0,
            "90-100%": 0,
            "N/A": 0,
        }

        for m in all_markets:
            price = m.yes_price
            if price is None:
                price_buckets["N/A"] += 1
            elif price < 0.1:
                price_buckets["0-10%"] += 1
            elif price < 0.2:
                price_buckets["10-20%"] += 1
            elif price < 0.3:
                price_buckets["20-30%"] += 1
            elif price < 0.4:
                price_buckets["30-40%"] += 1
            elif price < 0.5:
                price_buckets["40-50%"] += 1
            elif price < 0.6:
                price_buckets["50-60%"] += 1
            elif price < 0.7:
                price_buckets["60-70%"] += 1
            elif price < 0.8:
                price_buckets["70-80%"] += 1
            elif price < 0.9:
                price_buckets["80-90%"] += 1
            else:
                price_buckets["90-100%"] += 1

        print("\nYES Price Distribution:")
        for bucket, count in price_buckets.items():
            pct = count / len(all_markets) * 100
            bar = "█" * int(pct / 2)
            print(f"  {bucket:10} {count:5} ({pct:5.1f}%) {bar}")

        # ========================================
        # TIME TO RESOLUTION
        # ========================================
        print("\n" + "=" * 70)
        print("[4] TIME TO RESOLUTION")
        print("=" * 70)

        now = datetime.now(timezone.utc)
        time_buckets = {
            "< 1 hour": 0,
            "1-24 hours": 0,
            "1-7 days": 0,
            "1-4 weeks": 0,
            "1-3 months": 0,
            "3-12 months": 0,
            "1+ year": 0,
            "No end date": 0,
        }

        for m in all_markets:
            if m.end_date is None:
                time_buckets["No end date"] += 1
            else:
                # Make sure end_date is timezone-aware
                end = m.end_date
                if end.tzinfo is None:
                    end = end.replace(tzinfo=timezone.utc)
                delta = end - now
                hours = delta.total_seconds() / 3600

                if hours < 1:
                    time_buckets["< 1 hour"] += 1
                elif hours < 24:
                    time_buckets["1-24 hours"] += 1
                elif hours < 24 * 7:
                    time_buckets["1-7 days"] += 1
                elif hours < 24 * 28:
                    time_buckets["1-4 weeks"] += 1
                elif hours < 24 * 90:
                    time_buckets["1-3 months"] += 1
                elif hours < 24 * 365:
                    time_buckets["3-12 months"] += 1
                else:
                    time_buckets["1+ year"] += 1

        print("\nTime to Resolution:")
        for bucket, count in time_buckets.items():
            pct = count / len(all_markets) * 100
            bar = "█" * int(pct / 2)
            print(f"  {bucket:14} {count:5} ({pct:5.1f}%) {bar}")

        # ========================================
        # MARKET CATEGORIES (via tags)
        # ========================================
        print("\n" + "=" * 70)
        print("[5] MARKET CATEGORIES (Top Tags)")
        print("=" * 70)

        tag_counter = Counter()
        for event in events:
            for tag in event.tags:
                tag_counter[tag.label] += 1

        print("\nTop 20 Tags:")
        for tag, count in tag_counter.most_common(20):
            pct = count / len(events) * 100
            print(f"  {tag:30} {count:5} events ({pct:5.1f}%)")

        # ========================================
        # CATEGORIZE BY TYPE (Crypto vs Non-Crypto)
        # ========================================
        print("\n" + "=" * 70)
        print("[6] MARKET CATEGORIES (Crypto vs Non-Crypto)")
        print("=" * 70)

        crypto_keywords = ['bitcoin', 'btc', 'ethereum', 'eth', 'solana', 'sol',
                          'xrp', 'ripple', 'crypto', 'up or down', 'doge', 'memecoin']

        crypto_markets = []
        non_crypto_markets = []

        for m in all_markets:
            q_lower = m.question.lower()
            event = getattr(m, '_event', None)
            event_title = event.title.lower() if event else ""

            is_crypto = any(kw in q_lower or kw in event_title for kw in crypto_keywords)
            if is_crypto:
                crypto_markets.append(m)
            else:
                non_crypto_markets.append(m)

        print(f"\nCrypto markets: {len(crypto_markets)}")
        print(f"Non-crypto markets: {len(non_crypto_markets)}")

        # ========================================
        # NON-CRYPTO MARKETS (Most interesting for informational edge)
        # ========================================
        print("\n" + "=" * 70)
        print("[7] NON-CRYPTO MARKETS (Sorted by liquidity)")
        print("=" * 70)

        non_crypto_markets.sort(key=lambda m: m.liquidity, reverse=True)

        print(f"\nTop {min(25, len(non_crypto_markets))} non-crypto markets:")
        for i, m in enumerate(non_crypto_markets[:25], 1):
            event = getattr(m, '_event', None)
            event_title = event.title if event else "Unknown"
            tags = ", ".join(t.label for t in event.tags[:3]) if event else ""

            print(f"\n{i}. {m.question[:70]}")
            if m.yes_price:
                print(f"   YES: {m.yes_price:.1%} | Liquidity: ${m.liquidity:,.0f} | Volume: ${m.volume:,.0f}")
            else:
                print(f"   Liquidity: ${m.liquidity:,.0f} | Volume: ${m.volume:,.0f}")
            if m.end_date:
                days_left = (m.end_date.replace(tzinfo=timezone.utc) - now).days
                print(f"   Resolves in: {days_left} days | Tags: {tags}")
            print(f"   Slug: {m.slug}")

        # ========================================
        # HIGH-VALUE MARKETS (Best for betting)
        # ========================================
        print("\n" + "=" * 70)
        print("[8] HIGH-VALUE NON-CRYPTO MARKETS (Liq > $10K, price 15-85%)")
        print("=" * 70)

        high_value = [
            m for m in non_crypto_markets
            if m.liquidity >= 10000
            and m.yes_price is not None
            and 0.15 <= m.yes_price <= 0.85  # Not too certain
        ]

        print(f"\nFound {len(high_value)} high-value non-crypto markets:")
        high_value.sort(key=lambda m: m.liquidity, reverse=True)

        for m in high_value[:15]:
            event = getattr(m, '_event', None)
            event_title = event.title if event else "Unknown"
            print(f"\n  {m.question[:70]}...")
            print(f"    YES: {m.yes_price:.1%} | Liquidity: ${m.liquidity:,.0f}")
            print(f"    Event: {event_title[:50]}")
            if m.end_date:
                days_left = (m.end_date.replace(tzinfo=timezone.utc) - now).days
                print(f"    Resolves in: {days_left} days")

        # ========================================
        # SPREAD ANALYSIS (for top non-crypto markets)
        # ========================================
        print("\n" + "=" * 70)
        print("[9] SPREAD ANALYSIS (Top 10 liquid non-crypto markets)")
        print("=" * 70)

        # Get top non-crypto markets with token IDs
        markets_with_tokens = [m for m in non_crypto_markets if m.yes_token_id][:10]

        if markets_with_tokens:
            async with CLOBClient() as clob:
                token_ids = [m.yes_token_id for m in markets_with_tokens]
                spreads = await clob.get_spreads(token_ids)

                print("\nBid-Ask Spreads:")
                for m in markets_with_tokens:
                    spread_data = spreads.get(m.yes_token_id)
                    if spread_data and spread_data.spread is not None:
                        spread_pct = spread_data.spread * 100
                        print(f"  {m.question[:50]}...")
                        print(f"    Bid: {spread_data.bid:.4f} | Ask: {spread_data.ask:.4f} | Spread: {spread_pct:.2f}%")
                    else:
                        print(f"  {m.question[:50]}... - No spread data")

        # ========================================
        # APPLY HARD FILTERS
        # ========================================
        print("\n" + "=" * 70)
        print("[10] APPLYING HARD FILTERS")
        print("=" * 70)

        # Configure filters (minimal - just basic tradability)
        filter_config = FilterConfig(
            min_liquidity=10000,  # $10K minimum
            require_clob_tokens=True,
            require_active=True,
            min_hours_to_resolution=1,  # At least 1 hour
            max_hours_to_resolution=None,  # No max
            exclude_crypto=False,  # Include all market types
        )

        market_filter = MarketFilter(config=filter_config)

        # Build event title mapping
        event_titles = {}
        event_tags = {}
        for m in all_markets:
            event = getattr(m, '_event', None)
            if event:
                event_titles[m.id] = event.title
                event_tags[m.id] = [t.label for t in event.tags]

        # Apply filters
        passed_markets, filter_results = market_filter.filter_many(
            all_markets, event_titles
        )

        print(f"\nFilter Configuration:")
        print(f"  Min liquidity: ${filter_config.min_liquidity:,}")
        print(f"  Require CLOB tokens: {filter_config.require_clob_tokens}")
        print(f"  Min time to resolution: {filter_config.min_hours_to_resolution}h")
        print(f"  Max time to resolution: {filter_config.max_hours_to_resolution}h")
        print(f"  Exclude crypto: {filter_config.exclude_crypto}")

        print(f"\nFilter Results:")
        print(f"  Total markets: {len(all_markets)}")
        print(f"  Passed filters: {len(passed_markets)}")
        print(f"  Rejected: {len(all_markets) - len(passed_markets)}")

        # Show rejection reasons
        rejection_summary = market_filter.get_rejection_summary(filter_results)
        print(f"\nRejection Reasons:")
        for reason, count in rejection_summary.items():
            print(f"  {reason}: {count}")

        # ========================================
        # SCORE MARKETS
        # ========================================
        print("\n" + "=" * 70)
        print("[11] SCORING MARKETS")
        print("=" * 70)

        scorer = MarketScorer()

        # Build event data for scoring
        event_data = {}
        for m in passed_markets:
            event_data[m.id] = (
                event_titles.get(m.id, ""),
                event_tags.get(m.id, [])
            )

        # Score all passed markets
        scored_markets = scorer.score_many(passed_markets, event_data)

        print(f"\nScored {len(scored_markets)} markets")
        print(f"\nScoring Weights:")
        weights = scorer.weights
        print(f"  Liquidity: {weights.liquidity:.0%}")
        print(f"  Price Uncertainty: {weights.price_uncertainty:.0%}")
        print(f"  Time Value: {weights.time_value:.0%}")
        print(f"  Spread: {weights.spread:.0%}")
        print(f"  Activity: {weights.activity:.0%}")
        print(f"  Category Bonus: {weights.category_bonus:.0%}")

        # ========================================
        # TOP 10 OPPORTUNITIES
        # ========================================
        print("\n" + "=" * 70)
        print("[12] TOP 10 OPPORTUNITIES BY SCORE")
        print("=" * 70)

        for i, sm in enumerate(scored_markets[:10], 1):
            m = sm.market
            bd = sm.breakdown

            print(f"\n{'─' * 70}")
            print(f"#{i} | Score: {sm.score:.3f}")
            print(f"{'─' * 70}")
            print(f"Question: {m.question}")
            print(f"Event: {sm.event_title}")
            print(f"Tags: {', '.join(sm.tags[:5])}")

            print(f"\nMarket Data:")
            print(f"  YES Price: {m.yes_price:.1%}" if m.yes_price else "  YES Price: N/A")
            print(f"  Liquidity: ${m.liquidity:,.0f}")
            print(f"  Volume: ${m.volume:,.0f}")
            if m.end_date:
                days = (m.end_date.replace(tzinfo=timezone.utc) - now).days
                print(f"  Resolves in: {days} days")
            print(f"  Slug: {m.slug}")

            print(f"\nScore Breakdown:")
            print(f"  Liquidity Score:    {bd.liquidity_score:.2f} (weight: {weights.liquidity:.0%})")
            print(f"  Price Uncertainty:  {bd.price_uncertainty_score:.2f} (weight: {weights.price_uncertainty:.0%})")
            print(f"  Time Value:         {bd.time_value_score:.2f} (weight: {weights.time_value:.0%})")
            print(f"  Spread Score:       {bd.spread_score:.2f} (weight: {weights.spread:.0%})")
            print(f"  Activity Score:     {bd.activity_score:.2f} (weight: {weights.activity:.0%})")
            print(f"  Category Bonus:     {bd.category_bonus_score:.2f} (weight: {weights.category_bonus:.0%})")

            if bd.notes:
                print(f"\nNotes: {'; '.join(bd.notes)}")

    print("\n" + "=" * 70)
    print("EXPLORATION COMPLETE")
    print("=" * 70)


if __name__ == "__main__":
    asyncio.run(main())
