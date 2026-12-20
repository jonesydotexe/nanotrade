"""Nanotrade command line interface."""
import argparse
import json
import sys
from datetime import datetime, timezone
from . import __version__
from .feed import FeedError, fetch_order_book


def main(argv=None):
    parser = argparse.ArgumentParser(description="Public-only crypto market research")
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command", required=True)
    orderbook = sub.add_parser("orderbook", help="Fetch a UK market snapshot")
    orderbook.add_argument("--symbol", default="BTC-GBP")
    orderbook.add_argument("--limit", type=int, default=5)
    orderbook.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        book = fetch_order_book(args.symbol, args.limit)
    except FeedError as exc:
        print(f"nanotrade: {exc}", file=sys.stderr)
        return 1
    result = {
        "symbol": book.symbol, "region": book.region,
        "timestamp_utc": datetime.fromtimestamp(book.timestamp_ms / 1000,
                                               timezone.utc).isoformat(),
        "best_bid": str(book.bids[0].price), "best_ask": str(book.asks[0].price),
        "midpoint": str(book.midpoint), "spread": str(book.spread),
        "spread_bps": str(book.spread_bps),
        "bids": [{"price": str(x.price), "quantity": str(x.quantity)} for x in book.bids],
        "asks": [{"price": str(x.price), "quantity": str(x.quantity)} for x in book.asks],
    }
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        for key in ("symbol", "region", "timestamp_utc", "best_bid", "best_ask",
                    "midpoint", "spread", "spread_bps"):
            print(f"{key:15} {result[key]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
