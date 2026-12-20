"""Nanotrade command line interface."""
import argparse
import json
import sys
from datetime import datetime, timezone
from . import __version__
from .feed import FeedError, fetch_order_book
from .store import DEFAULT_DB, StoreError, read_history, record_snapshot


def snapshot_result(book):
    return {
        "symbol": book.symbol, "region": book.region,
        "timestamp_utc": datetime.fromtimestamp(book.timestamp_ms / 1000,
                                               timezone.utc).isoformat(),
        "best_bid": str(book.bids[0].price), "best_ask": str(book.asks[0].price),
        "midpoint": str(book.midpoint), "spread": str(book.spread),
        "spread_bps": str(book.spread_bps),
        "bids": [{"price": str(x.price), "quantity": str(x.quantity)} for x in book.bids],
        "asks": [{"price": str(x.price), "quantity": str(x.quantity)} for x in book.asks],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="Public-only crypto market research")
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command", required=True)
    orderbook = sub.add_parser("orderbook", help="Fetch a UK market snapshot")
    record = sub.add_parser("record", help="Fetch once and save a UK market snapshot")
    history = sub.add_parser("history", help="Inspect locally recorded snapshots (offline)")
    for command in (orderbook, record, history):
        command.add_argument("--symbol", default="BTC-GBP")
        command.add_argument("--json", action="store_true")
    for command in (orderbook, record):
        command.add_argument("--limit", type=int, default=5, help="Number of order-book levels")
    for command in (record, history):
        command.add_argument("--db", default=str(DEFAULT_DB), help="Local SQLite path")
    history.add_argument("--limit", type=int, default=20, help="Number of recent snapshots")

    args = parser.parse_args(argv)
    try:
        if args.command == "history":
            results = [snapshot_result(book) for book in
                       read_history(args.db, args.symbol, args.limit)]
            if args.json:
                print(json.dumps(results, indent=2))
            elif not results:
                print("No locally recorded snapshots.")
            else:
                print("timestamp_utc                        symbol       bid             ask             spread_bps")
                for row in results:
                    print(f"{row['timestamp_utc']:36} {row['symbol']:12} {row['best_bid']:15} "
                          f"{row['best_ask']:15} {row['spread_bps']}")
            return 0

        book = fetch_order_book(args.symbol, args.limit)
        result = snapshot_result(book)
        if args.command == "record":
            result["recorded"] = record_snapshot(args.db, book)
    except (FeedError, StoreError) as exc:
        print(f"nanotrade: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        for key in ("symbol", "region", "timestamp_utc", "best_bid", "best_ask",
                    "midpoint", "spread", "spread_bps", "recorded"):
            if key in result:
                print(f"{key:15} {result[key]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
