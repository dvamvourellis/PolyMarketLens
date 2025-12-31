"""Quick test script to verify API clients work."""

import asyncio
import sys
sys.path.insert(0, ".")

from polymarketlens.markets.gamma_client import GammaClient
from polymarketlens.markets.clob_client import CLOBClient


async def main():
    print("=" * 70)
    print("POLYMARKET API TEST - Gamma & CLOB Clients")
    print("=" * 70)

    async with GammaClient() as gamma:
        # Get active events
        print("\n[1] GAMMA API - Fetching Active Events")
        print("-" * 50)
        events = await gamma.get_events(closed=False, limit=100)
        print(f"Total events fetched: {len(events)}")

        # Find events with liquidity for better examples
        events_with_liquidity = [e for e in events if e.liquidity > 1000]
        print(f"Events with >$1000 liquidity: {len(events_with_liquidity)}")

        # Show top 5 events by liquidity (more reliable than volume for finding active markets)
        print("\nTop 5 Events by Liquidity:")
        sorted_events = sorted(events, key=lambda e: e.liquidity, reverse=True)[:5]
        for i, event in enumerate(sorted_events, 1):
            print(f"  {i}. {event.title[:60]}...")
            print(f"     Volume: ${event.volume:,.0f} | Liquidity: ${event.liquidity:,.0f}")
            print(f"     Markets: {len(event.markets)} | Slug: {event.slug}")

        # Get tags
        print("\n[2] GAMMA API - Market Categories (Tags)")
        print("-" * 50)
        tags = await gamma.get_tags()
        print(f"Total tags: {len(tags)}")
        print("Sample tags:", ", ".join(t.label for t in tags[:10]))

        # Find a market with good liquidity for CLOB testing
        print("\n[3] CLOB API - Order Book & Pricing")
        print("-" * 50)

        test_market = None
        for event in sorted_events:
            for market in event.markets:
                if market.yes_token_id and market.liquidity > 100:
                    test_market = market
                    test_event = event
                    break
            if test_market:
                break

        if test_market:
            print(f"Testing with market: {test_market.question[:70]}...")
            print(f"From event: {test_event.title}")
            print(f"YES token: {test_market.yes_token_id[:30]}...")

            async with CLOBClient() as clob:
                # Get order book
                book = await clob.get_order_book(test_market.yes_token_id)
                if book:
                    print(f"\nOrder Book (YES side):")
                    print(f"  Best Bid: {book.best_bid:.4f}" if book.best_bid else "  Best Bid: None")
                    print(f"  Best Ask: {book.best_ask:.4f}" if book.best_ask else "  Best Ask: None")
                    print(f"  Spread: {book.spread:.4f}" if book.spread else "  Spread: None")
                    print(f"  Midpoint: {book.midpoint:.4f}" if book.midpoint else "  Midpoint: None")
                    print(f"  Bid Levels: {len(book.bids)}")
                    print(f"  Ask Levels: {len(book.asks)}")
                    print(f"  Total Bid Liquidity: {book.total_bid_liquidity:,.2f}")
                    print(f"  Total Ask Liquidity: {book.total_ask_liquidity:,.2f}")

                    # Show top bid/ask levels
                    if book.bids:
                        print("\n  Top 3 Bids:")
                        for level in sorted(book.bids, key=lambda x: x.price, reverse=True)[:3]:
                            print(f"    Price: {level.price:.4f} | Size: {level.size:,.2f}")
                    if book.asks:
                        print("  Top 3 Asks:")
                        for level in sorted(book.asks, key=lambda x: x.price)[:3]:
                            print(f"    Price: {level.price:.4f} | Size: {level.size:,.2f}")

                # Get midpoint directly
                midpoint = await clob.get_midpoint(test_market.yes_token_id)
                print(f"\n  Direct Midpoint API: {midpoint:.4f}" if midpoint else "\n  Direct Midpoint API: None")

                # Get price
                price = await clob.get_price(test_market.yes_token_id, side="buy")
                if price:
                    print(f"  Buy Price: {price.price:.4f}")

        else:
            print("No suitable market found for CLOB testing")

        # Search for non-crypto markets
        print("\n[4] GAMMA API - Searching Markets")
        print("-" * 50)
        search_results = await gamma.search_markets("Trump", limit=5)
        if search_results:
            print(f"Search results for 'Trump': {len(search_results)} markets")
            for market in search_results[:3]:
                print(f"  - {market.question[:65]}...")
                print(f"    YES: {market.yes_price:.2%}" if market.yes_price else "    YES: N/A")
        else:
            print("No search results found")

    print("\n" + "=" * 70)
    print("API TEST COMPLETE")
    print("=" * 70)


if __name__ == "__main__":
    asyncio.run(main())
