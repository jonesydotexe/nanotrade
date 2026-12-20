from contextlib import redirect_stdout
from dataclasses import replace
from decimal import Decimal
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from nanotrade.__main__ import main
from nanotrade.backtest import (
    BENCHMARKS, Signal, SimulationError, simulate
)
from nanotrade.feed import Level, OrderBook
from nanotrade.store import record_snapshot

D = Decimal
T = 1785313433816


def book(index, bid="99", ask="100", size="10"):
    return OrderBook("BTC-GBP", "UK", T + index * 1000,
                     (Level(D(bid), D(size)),), (Level(D(ask), D(size)),))


def run(books, policy=BENCHMARKS["buy-hold"], **kw):
    params = dict(initial_cash="100", fee_bps="0", quantity_step="0.01")
    params.update(kw)
    return simulate(books, policy, **params)


class BacktestTests(unittest.TestCase):
    def test_cash_baseline(self):
        result = run([book(0), book(1)], BENCHMARKS["cash"])
        self.assertEqual(result.final_equity, D(100))
        self.assertEqual(result.max_drawdown_pct, D(0))
        self.assertEqual(result.fills, ())

    def test_next_snapshot_execution_no_lookahead(self):
        result = run([book(0, "49", "50"), book(1, "99", "100")])
        self.assertEqual(result.fills[0].timestamp_ms, T + 1000)
        self.assertEqual(result.fills[0].quantity, D("1"))
        self.assertEqual(result.final_equity, D("99"))
        self.assertEqual(result.max_drawdown_pct, D("1"))

    def test_fee_budget_and_quantity_step(self):
        result = run([book(0), book(1)], fee_bps="100")
        self.assertEqual(result.final_units, D("0.99"))
        self.assertEqual(result.total_fees, D("0.99"))
        self.assertEqual(result.final_cash, D("0.01"))

    def test_partial_depth_multiple_levels(self):
        later = replace(book(1, size="0.1"),
                        asks=(Level(D("100"), D("0.1")), Level(D("101"), D("0.2"))))
        result = run([book(0), later])
        self.assertEqual(result.final_units, D("0.3"))
        self.assertEqual(result.final_cash, D("69.8"))
        self.assertEqual(result.fills[0].gross_quote, D("30.2"))

    def test_sell_uses_bid_no_short(self):
        def policy(i, b, p):
            return Signal("buy", D(1)) if i == 0 else Signal("sell", D(1))
        result = run([book(0), book(1), book(2, "110", "111")], policy)
        self.assertEqual(result.final_units, D(0))
        self.assertEqual(result.final_cash, D(110))
        self.assertEqual([f.side for f in result.fills], ["buy", "sell"])
        self.assertTrue(result.terminal_signal_unexecuted)

    def test_sell_without_holdings_unfilled(self):
        result = run([book(0), book(1)], lambda *args: Signal("sell", D(1)))
        self.assertEqual(result.final_cash, D(100))
        self.assertEqual(result.unfilled_signals, 1)

    def test_sell_fee_and_remaining_depth(self):
        def policy(i, b, p):
            return Signal("buy", D(1)) if i == 0 else Signal("sell", D(1))
        result = run([book(0), book(1), book(2, "110", "111", "0.20")],
                     policy, fee_bps="100")
        self.assertEqual(result.final_units, D("0.79"))
        self.assertEqual(result.fills[-1].remaining, D("0.79"))
        self.assertEqual(result.fills[-1].fee_quote, D("0.22"))
        self.assertEqual(result.final_cash, D("21.79"))

    def test_no_fill_below_quantity_step(self):
        result = run([book(0), book(1)], initial_cash="0.01")
        self.assertEqual(result.unfilled_signals, 1)
        self.assertEqual(result.final_cash, D("0.01"))

    def test_crossed_book_refused(self):
        with self.assertRaises(SimulationError):
            run([book(0), book(1, "101", "100")])

    def test_drawdown_tracks_peak(self):
        result = run([book(0), book(1), book(2, "120", "121"), book(3, "90", "91")])
        self.assertEqual(result.max_drawdown_pct, D("25"))
        self.assertEqual(result.return_pct, D("-10"))

    def test_expired_signal(self):
        result = run([book(0), book(1000)], max_execution_gap_ms=10_000)
        self.assertEqual(result.expired_signals, 1)
        self.assertEqual(result.final_units, D(0))

    def test_reject_bad_order_or_market(self):
        for observations in ([book(0)], [book(1), book(0)],
                             [book(0), book(0)], [book(0), replace(book(1), symbol="ETH-GBP")]):
            with self.subTest(observations=observations):
                with self.assertRaises(SimulationError):
                    run(observations)

    def test_reject_bad_signal_or_cost(self):
        with self.assertRaises(SimulationError):
            run([book(0), book(1)], lambda *args: Signal("buy", D("2")))
        for fee in ("NaN", "-1", "Infinity"):
            with self.assertRaises(SimulationError):
                run([book(0), book(1)], fee_bps=fee)

    def test_repeatable_results(self):
        books = [book(0), book(1), book(2, "105", "106")]
        self.assertEqual(run(books, fee_bps="10"), run(books, fee_bps="10"))

    def test_cli_offline(self):
        with TemporaryDirectory() as directory:
            db = Path(directory) / "market.sqlite3"
            record_snapshot(db, book(0))
            record_snapshot(db, book(1))
            with patch("nanotrade.__main__.fetch_order_book") as fetch, redirect_stdout(io.StringIO()) as out:
                self.assertEqual(main(["backtest", "--db", str(db), "--benchmark",
                                       "buy-hold", "--fee-bps", "0", "--json"]), 0)
                report = json.loads(out.getvalue())
                self.assertEqual(report["observations"], 2)
                self.assertEqual(D(report["final_equity"]), D("99"))
                fetch.assert_not_called()
