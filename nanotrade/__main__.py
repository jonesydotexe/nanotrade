"""Nanotrade command line interface."""
import argparse
from dataclasses import asdict
import json
import sys
from datetime import datetime, timezone
from . import __version__
from .feed import FeedError, fetch_order_book
from .backtest import SimulationError, simulate
from .strategies import STRATEGIES, compare, make_policy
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

    backtest = sub.add_parser("backtest", help="Offline strategy simulation (virtual only)")
    comparison = sub.add_parser("compare", help="Compare fixed virtual policies on identical observations")
    for command in (backtest, comparison):
        command.add_argument("--symbol", default="BTC-GBP")
        command.add_argument("--db", default=str(DEFAULT_DB))
        command.add_argument("--limit", type=int, default=1000, help="Latest local snapshots to replay")
        command.add_argument("--cash", default="100", help="Initial virtual quote currency")
        command.add_argument("--fee-bps", required=True, help="Assumed fee per fill in basis points")
        command.add_argument("--quantity-step", default="0.00000001")
        command.add_argument("--max-gap-seconds", type=int, default=300)
        command.add_argument("--json", action="store_true")
    backtest.add_argument("--strategy", "--benchmark", dest="benchmark",
                          choices=STRATEGIES, default="cash")

    args = parser.parse_args(argv)
    try:
        if args.command in {"backtest", "compare"}:
            books = list(reversed(read_history(args.db, args.symbol, args.limit)))
            config = dict(initial_cash=args.cash, fee_bps=args.fee_bps,
                          quantity_step=args.quantity_step,
                          max_execution_gap_ms=args.max_gap_seconds * 1000)
            assumptions = {"fee_bps": args.fee_bps, "quantity_step": args.quantity_step,
                           "max_gap_seconds": args.max_gap_seconds,
                           "observations": len(books)}
            if args.command == "compare":
                comparison_results = compare(books, **config)
                report = {}
                for name, result in comparison_results.items():
                    report[name] = {"initial_cash": result.initial_cash,
                                    "final_equity": result.final_equity,
                                    "return_pct": result.return_pct,
                                    "max_drawdown_pct": result.max_drawdown_pct,
                                    "total_fees": result.total_fees,
                                    "fills": len(result.fills),
                                    "expired_signals": result.expired_signals,
                                    "unfilled_signals": result.unfilled_signals}
                if args.json:
                    print(json.dumps({"symbol": books[0].symbol, **assumptions,
                                      "warning": "Illustrative simulation, not evidence of an edge.",
                                      "strategies": report}, default=str, indent=2))
                else:
                    print("SIMULATION ONLY — identical observations and assumed costs")
                    print(f"{'strategy':18} {'equity':>14} {'return %':>12} {'drawdown %':>12} {'fees':>12} {'fills':>7}")
                    for name, row in report.items():
                        print(f"{name:18} {row['final_equity']:14.4f} {row['return_pct']:12.3f} "
                              f"{row['max_drawdown_pct']:12.3f} {row['total_fees']:12.4f} {row['fills']:7}")
                    print("Results do not establish a profitable edge.")
                return 0
            result = simulate(books, make_policy(args.benchmark), **config)
            data = asdict(result)
            data.update({"benchmark": args.benchmark, **assumptions})
            if args.json:
                print(json.dumps(data, default=str, indent=2))
            else:
                print("SIMULATION ONLY — best-bid marked equity, not a liquidation value")
                for key, value in data.items():
                    if key not in {"fills", "points"}:
                        print(f"{key:28} {value}")
                print(f"{'fill count':28} {len(result.fills)}")
            return 0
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
    except (FeedError, StoreError, SimulationError) as exc:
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
