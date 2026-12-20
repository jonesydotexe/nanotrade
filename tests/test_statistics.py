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
from nanotrade.backtest import Signal, SimulationError, simulate
from nanotrade.feed import Level, OrderBook
from nanotrade.statistics import describe, chronological_holdout
from nanotrade.store import record_snapshot

D=Decimal
T=1785313433816
CONFIG=dict(initial_cash="100",fee_bps="0",quantity_step="0.01",max_execution_gap_ms=300000)


def book(i,bid="99",ask="100"):
    return OrderBook("BTC-GBP","UK",T+i*1000,(Level(D(bid),D(100)),),(Level(D(ask),D(100)),))


class StatisticsTests(unittest.TestCase):
    def test_realized_sell_event_mean_and_costs(self):
        def policy(i,b,p):
            return Signal("buy",D(1)) if i==0 else Signal("sell",D(1)) if i==1 else Signal()
        result=simulate([book(0),book(1),book(2,"110","111")],policy,**CONFIG)
        report=describe(result)
        self.assertEqual(report["realized_sell_events"],1)
        self.assertEqual(report["mean_realized_sell_pnl_quote"],D(10))
        self.assertEqual(report["positive_sell_event_pct"],D(100))
        self.assertEqual(report["defined_return_intervals"],2)
        self.assertGreater(report["sample_observation_volatility_pct"],0)

    def test_cash_without_sells_does_not_invent_expectancy(self):
        result=simulate([book(0),book(1)],lambda *args:Signal(),**CONFIG)
        report=describe(result)
        self.assertIsNone(report["mean_realized_sell_pnl_quote"])
        self.assertIsNone(report["positive_sell_event_pct"])
        self.assertIsNone(report["sample_observation_volatility_pct"])
        self.assertEqual(report["mean_observation_return_pct"],0)

    def test_fee_included_in_realized_sell_pnl(self):
        def policy(i,b,p):
            return Signal("buy",D(1)) if i==0 else Signal("sell",D(1)) if i==1 else Signal()
        config={**CONFIG,"fee_bps":"100"}
        result=simulate([book(0),book(1),book(2,"110","111")],policy,**config)
        report=describe(result)
        self.assertEqual(report["realized_total_quote"],result.final_cash-D(100))

    def test_holdout_disjoint_and_fresh_capital(self):
        books=[book(i) for i in range(48)]
        report=chronological_holdout(books,**CONFIG)
        d,h=report["development"],report["holdout"]
        self.assertEqual((d["observations"],h["observations"]),(33,15))
        self.assertLess(d["last_timestamp_ms"],h["first_timestamp_ms"])
        for segment in (d,h):
            self.assertEqual(segment["strategies"]["cash"]["initial_cash"],100)
            self.assertEqual(segment["strategies"]["cash"]["return_pct"],0)
            self.assertEqual(segment["strategies"]["buy-hold"]["excess_vs_buy_hold_pp"],0)
        self.assertEqual(report,chronological_holdout(books,**CONFIG))

    def test_tail_changes_do_not_change_development(self):
        original=[book(i) for i in range(48)]
        changed=[*original[:33],*(book(i,"120","121") for i in range(33,48))]
        self.assertEqual(chronological_holdout(original,**CONFIG)["development"],
                         chronological_holdout(changed,**CONFIG)["development"])

    def test_insufficient_data_and_invalid_split(self):
        with self.assertRaises(SimulationError):
            chronological_holdout([book(i) for i in range(13)],**CONFIG)
        with self.assertRaises(SimulationError):
            chronological_holdout([book(i) for i in range(48)],split_percent=90,**CONFIG)

    def test_evaluate_cli_offline(self):
        with TemporaryDirectory() as temp:
            db=Path(temp)/"history.sqlite3"
            for i in range(48):
                record_snapshot(db,book(i))
            with patch("nanotrade.__main__.fetch_order_book") as fetch, redirect_stdout(io.StringIO()) as out:
                self.assertEqual(main(["evaluate","--db",str(db),"--fee-bps","0","--json"]),0)
                self.assertEqual(json.loads(out.getvalue())["holdout"]["observations"],15)
                fetch.assert_not_called()
