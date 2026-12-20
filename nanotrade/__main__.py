"""Nanotrade command line interface."""
import argparse
from dataclasses import asdict
import json
import os
import sys
from contextlib import nullcontext
from pathlib import Path
from datetime import datetime, timezone
from . import __version__
from .feed import FeedError, fetch_order_book
from .backtest import SimulationError, simulate
from .strategies import STRATEGIES, compare, make_policy
from .store import DEFAULT_DB, StoreError, read_history, record_snapshot
from .journal import JournalError, journal_summary, load_journal
from .quality import summarize_quality
from .statistics import chronological_holdout
from .session import run_session, validate_collection, validate_paper
from .scanner import collect_scan
from .monitor import collect_monitor, load_monitor, summarize_monitor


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
    evaluation = sub.add_parser("evaluate", help="Chronological fixed-policy holdout and descriptive statistics")
    for command in (backtest, comparison, evaluation):
        command.add_argument("--symbol", default="BTC-GBP")
        command.add_argument("--db", default=str(DEFAULT_DB))
        command.add_argument("--limit", type=int, default=1000, help="Latest local snapshots to replay")
        command.add_argument("--cash", default="100", help="Initial virtual quote currency")
        command.add_argument("--fee-bps", required=True, help="Assumed fee per fill in basis points")
        command.add_argument("--quantity-step", default="0.00000001")
        command.add_argument("--max-gap-seconds", type=int, default=300)
        command.add_argument("--json", action="store_true")
    evaluation.add_argument("--split-percent", type=int, default=70, help="Development percentage (50–80)")
    backtest.add_argument("--strategy", "--benchmark", dest="benchmark",
                          choices=STRATEGIES, default="cash")

    collect = sub.add_parser("collect", help="Bounded foreground public snapshot collection")
    paper = sub.add_parser("paper", help="Bounded public-data virtual paper session")
    for command in (collect, paper):
        command.add_argument("--symbol", default="BTC-GBP")
        command.add_argument("--db", default=str(DEFAULT_DB))
        command.add_argument("--count", type=int, default=12,
                             help="Maximum number of public GET requests")
        command.add_argument("--interval", type=int, default=10,
                             help="Seconds between completed requests (2–60)")
        command.add_argument("--limit", type=int, default=5, help="Order-book levels")
        command.add_argument("--json", action="store_true", help="Final summary as JSON")
    paper.add_argument("--strategy", choices=STRATEGIES, default="cash")
    paper.add_argument("--cash", default="100", help="Initial virtual quote currency")
    paper.add_argument("--fee-bps", required=True, help="Assumed per-fill fee in basis points")
    paper.add_argument("--quantity-step", default="0.00000001")
    paper.add_argument("--max-gap-seconds", type=int, default=300)
    paper.add_argument("--journal", type=Path, help="New local JSON journal path (never overwritten)")

    quality = sub.add_parser("quality", help="Summarize recorded data coverage and spreads")
    quality.add_argument("--symbol", default="BTC-GBP")
    quality.add_argument("--db", default=str(DEFAULT_DB))
    quality.add_argument("--limit", type=int, default=1000)
    quality.add_argument("--max-gap-seconds", type=int, default=300)
    quality.add_argument("--json", action="store_true")
    journal_review = sub.add_parser("journal", help="Validate and review a local paper-session JSON file")
    journal_review.add_argument("path", type=Path)
    journal_review.add_argument("--json", action="store_true")

    scan = sub.add_parser("scan", help="Record public UK GBP catalogue, quotes and optional bounded depth as JSON")
    scan.add_argument("--depth-books", type=int, default=3, help="Alphabetically sampled books, 0–5")
    monitor = sub.add_parser("monitor", help="Capture a bounded public GBP ticker session as JSON")
    monitor.add_argument("--count", type=int, default=3, help="Number of rounds (2–12)")
    monitor.add_argument("--interval", type=int, default=10, help="Seconds after each completed round (5–60)")
    spreads = sub.add_parser("spreads", help="Offline spread statistics for a monitor JSON file")
    spreads.add_argument("path", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "monitor":
            print(json.dumps(collect_monitor(args.count, args.interval), separators=(",", ":")))
            return 0
        if args.command == "spreads":
            print(json.dumps(summarize_monitor(load_monitor(args.path)), indent=2))
            return 0
        if args.command == "scan":
            print(json.dumps(collect_scan(args.depth_books), indent=2))
            return 0
        if args.command == "journal":
            summary = journal_summary(load_journal(args.path))
            summary["warning"] = "Virtual session only; internal check is not source authentication."
            if args.json:
                print(json.dumps(summary, indent=2))
            else:
                for key, value in summary.items():
                    if key != "virtual_result":
                        print(f"{key:25} {value}")
                if summary["virtual_result"] is not None:
                    for key, value in summary["virtual_result"].items():
                        print(f"{key:25} {value}")
                else:
                    print("No virtual result available.")
            return 0
        if args.command == "quality":
            report = summarize_quality(reversed(read_history(args.db, args.symbol, args.limit)),
                                       max_gap_seconds=args.max_gap_seconds)
            if args.json:
                print(json.dumps(report, default=str, indent=2))
            else:
                print("Recorded coverage only — not a complete market feed")
                for key, value in report.items():
                    print(f"{key:25} {value}")
            return 0
        if args.command in {"collect", "paper"}:
            validate_collection(args.symbol, args.count, args.interval, args.limit)
            strategy = args.strategy if args.command == "paper" else None
            config = None
            journal = getattr(args, "journal", None)
            if strategy is not None:
                config = dict(initial_cash=args.cash, fee_bps=args.fee_bps,
                              quantity_step=args.quantity_step,
                              max_execution_gap_ms=args.max_gap_seconds * 1000)
                if args.count < 2:
                    raise SimulationError("paper requires at least two requested observations")
                validate_paper(strategy, config)

            def progress(book, count, duplicate, result):
                # Keep stdout machine-readable with --json.
                line = (f"{snapshot_result(book)['timestamp_utc']} observation={count} "
                        f"bid={book.bids[0].price} ask={book.asks[0].price}")
                if duplicate:
                    line += " duplicate"
                if result is not None:
                    line += f" virtual_equity={result.final_equity:.8f} virtual_fills={len(result.fills)}"
                print(line, file=sys.stderr, flush=True)

            # Reserve a new journal file before contacting the exchange.
            try:
                if journal is not None:
                    if journal.resolve() == Path(args.db).resolve():
                        raise StoreError("journal path must differ from market database")
                    journal.parent.mkdir(parents=True, exist_ok=True)
                with (open(journal, "x", encoding="utf-8", opener=lambda path, flags: os.open(path, flags, 0o600)) if journal is not None else nullcontext()) as handle:
                    report = run_session(db=args.db, symbol=args.symbol, count=args.count,
                                         interval_seconds=args.interval, limit=args.limit,
                                         strategy=strategy, paper_config=config,
                                         on_observation=progress)
                    data = report.as_dict()
                    if handle is not None:
                        json.dump(data, handle, default=str, indent=2)
                        handle.write("\n")
            except OSError as exc:
                raise StoreError(f"could not open or write session journal: {exc}") from exc
            if args.json:
                print(json.dumps(data, default=str, indent=2))
            else:
                print(f"{report.mode} | {report.status} | {report.observations} unique observations")
                print(f"public GET attempts: {report.attempted}/{report.requested}; stored: {report.inserted}; duplicates: {report.duplicates}")
                if report.paper is not None:
                    print(f"Virtual final marked equity: {report.paper.final_equity:.8f}; "
                          f"virtual fills: {len(report.paper.fills)}; assumed fees: {report.paper.total_fees:.8f}")
                elif strategy is not None:
                    print("Insufficient unique observations for a virtual result.")
                if report.error:
                    print(f"Stopped: {report.error}", file=sys.stderr)
                if journal is not None:
                    print(f"Local journal: {journal}")
            return {"completed": 0, "aborted": 1, "interrupted": 130}[report.status]

        if args.command in {"backtest", "compare", "evaluate"}:
            books = list(reversed(read_history(args.db, args.symbol, args.limit)))
            config = dict(initial_cash=args.cash, fee_bps=args.fee_bps,
                          quantity_step=args.quantity_step,
                          max_execution_gap_ms=args.max_gap_seconds * 1000)
            assumptions = {"fee_bps": args.fee_bps, "quantity_step": args.quantity_step,
                           "max_gap_seconds": args.max_gap_seconds,
                           "observations": len(books)}
            if args.command == "evaluate":
                report = chronological_holdout(books, split_percent=args.split_percent, **config)
                report["assumptions"] = assumptions
                if args.json:
                    print(json.dumps(report, default=str, indent=2))
                else:
                    print("SIMULATION ONLY — disjoint chronological segments; no fitting or state transfer")
                    print(f"Development: {report['development']['observations']} observations | Holdout: {report['holdout']['observations']} observations")
                    print(f"{'strategy':18} {'dev ret %':>12} {'hold ret %':>12} {'hold dd %':>12} {'obs vol %':>12} {'sell mean':>12}")
                    for name,d in report["development"]["strategies"].items():
                        h=report["holdout"]["strategies"][name]
                        vol=h["sample_observation_volatility_pct"]
                        realized=h["mean_realized_sell_pnl_quote"]
                        print(f"{name:18} {d['return_pct']:12.3f} {h['return_pct']:12.3f} "
                              f"{h['drawdown_pct']:12.3f} {str(round(vol,4)) if vol is not None else 'n/a':>12} "
                              f"{str(round(realized,4)) if realized is not None else 'n/a':>12}")
                    print(report["warning"])
                return 0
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
    except (FeedError, StoreError, SimulationError, JournalError) as exc:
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
