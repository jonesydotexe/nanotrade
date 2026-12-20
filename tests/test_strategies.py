from contextlib import redirect_stdout
from decimal import Decimal
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from nanotrade.__main__ import main
from nanotrade.backtest import Portfolio, Signal, SimulationError
from nanotrade.feed import Level, OrderBook
from nanotrade.store import record_snapshot
from nanotrade.strategies import STRATEGIES, compare, make_policy, target_exposure

D = Decimal
T = 1785313433816


def book(i, price):
    mid = D(price)
    return OrderBook("BTC-GBP", "UK", T + i * 1000,
                     (Level(mid-D("0.01"), D(100)),),
                     (Level(mid+D("0.01"), D(100)),))


def sample():
    return [book(i, 100 + (i if i < 18 else 36-i)) for i in range(30)]


class StrategyTests(unittest.TestCase):
    def test_targets_and_bounds(self):
        snap = book(0, 100)
        self.assertEqual(target_exposure(snap, Portfolio(D(100)), D("0.5")), Signal("buy", D("0.5")))
        self.assertEqual(target_exposure(snap, Portfolio(D(0), D(1)), D(0)), Signal("sell", D(1)))
        self.assertEqual(target_exposure(snap, Portfolio(D(50), D("0.5")), D("0.5")), Signal())

    def test_trend_warmup_then_fresh_policy(self):
        policy = make_policy("trend")
        holdings = Portfolio(D(100))
        for i in range(11):
            self.assertEqual(policy(i, book(i, 100+i), holdings), Signal())
        self.assertEqual(policy(11, book(11, 111), holdings), Signal("buy", D(1)))
        self.assertEqual(make_policy("trend")(0, book(0, 100), holdings), Signal())

    def test_mean_reversion_reference_excludes_observation(self):
        policy = make_policy("mean-reversion")
        holdings = Portfolio(D(100))
        for i in range(10):
            self.assertEqual(policy(i, book(i, 100), holdings), Signal())
        self.assertEqual(policy(10, book(10, 99), holdings), Signal("buy", D("0.5")))

    def test_same_dataset_and_repeatability(self):
        kwargs = dict(initial_cash="100", fee_bps="10")
        results = compare(sample(), **kwargs)
        self.assertEqual(tuple(results), STRATEGIES)
        self.assertEqual(results, compare(sample(), **kwargs))
        for name, result in results.items():
            self.assertEqual(result.initial_cash, D(100))
            self.assertEqual(len(result.points), 30)
            self.assertTrue(all(p.cash >= 0 and p.units >= 0 for p in result.points))
        self.assertEqual(results["cash"].final_equity, D(100))
        self.assertTrue(results["rebalance"].fills)

    def test_comparison_rejects_insufficient_observations(self):
        with self.assertRaises(SimulationError):
            compare(sample()[:12], initial_cash="100", fee_bps="10")

    def test_cli_comparison_offline(self):
        with TemporaryDirectory() as directory:
            db = Path(directory) / "market.sqlite3"
            for snap in sample():
                record_snapshot(db, snap)
            with patch("nanotrade.__main__.fetch_order_book") as fetch, redirect_stdout(io.StringIO()) as out:
                self.assertEqual(main(["compare", "--db", str(db), "--fee-bps", "10", "--json"]), 0)
                report = json.loads(out.getvalue())
                self.assertEqual(report["observations"], 30)
                self.assertEqual(tuple(report["strategies"]), STRATEGIES)
                fetch.assert_not_called()
