from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from decimal import Decimal
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from nanotrade.__main__ import main
from nanotrade.feed import FeedError, Level, OrderBook
from nanotrade.session import run_session
from nanotrade.store import StoreError

D = Decimal
T = 1785313433816
BOOK = OrderBook("BTC-GBP", "UK", T, (Level(D(99), D(1)),), (Level(D(100), D(1)),))
NEXT = replace(BOOK, timestamp_ms=T+10000)
CONFIG = dict(initial_cash="100", fee_bps="10", quantity_step="0.01",
              max_execution_gap_ms=300000)


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.record = Mock(return_value=True)
        self.sleep = Mock()

    def run_with(self, effects, **kwargs):
        fetch = Mock(side_effect=effects)
        params = dict(db="unused", count=len(effects), interval_seconds=10,
                      fetch=fetch, record=self.record, sleep=self.sleep)
        params.update(kwargs)
        return run_session(**params), fetch

    def test_bounded_and_sequential(self):
        report, fetch = self.run_with([BOOK, NEXT])
        self.assertEqual(report.status, "completed")
        self.assertEqual(report.attempted, 2)
        self.assertEqual(report.observations, 2)
        self.assertEqual(fetch.call_count, 2)
        self.sleep.assert_called_once_with(10)

    def test_public_error_stops_without_retry(self):
        report, fetch = self.run_with([BOOK, FeedError("rate limited"), NEXT])
        self.assertEqual(report.status, "aborted")
        self.assertEqual(report.error, "rate limited")
        self.assertEqual(fetch.call_count, 2)
        self.assertEqual(report.observations, 1)
        self.assertEqual(self.record.call_count, 1)

    def test_duplicate_timestamp_not_a_new_paper_observation(self):
        self.record.side_effect = [True, False, True]
        report, _ = self.run_with([BOOK, BOOK, NEXT], strategy="buy-hold", paper_config=CONFIG)
        self.assertEqual(report.duplicates, 1)
        self.assertEqual(report.observations, 2)
        self.assertEqual(report.paper.fills[0].timestamp_ms, NEXT.timestamp_ms)

    def test_conflict_or_regression_stops(self):
        for other in (replace(BOOK, asks=(Level(D(101), D(1)),)),
                      replace(BOOK, timestamp_ms=T-1)):
            with self.subTest(other=other):
                report, fetch = self.run_with([BOOK, other, NEXT])
                self.assertEqual(report.status, "aborted")
                self.assertEqual(fetch.call_count, 2)

    def test_wrong_symbol_or_region_stops(self):
        report, fetch = self.run_with([replace(BOOK, region="EEA"), NEXT])
        self.assertEqual(report.status, "aborted")
        self.assertEqual(fetch.call_count, 1)
        self.record.assert_not_called()

    def test_paper_partial_result_preserved_on_data_failure(self):
        report, _ = self.run_with([BOOK, NEXT, FeedError("offline")],
                                  strategy="buy-hold", paper_config=CONFIG)
        self.assertEqual(report.status, "aborted")
        self.assertEqual(len(report.paper.fills), 1)
        self.assertEqual(len(report.paper.points), 2)
        self.assertGreaterEqual(report.paper.final_cash, D(0))
        self.assertGreaterEqual(report.paper.final_units, D(0))

    def test_paper_interrupt_preserves_observations(self):
        report, _ = self.run_with([BOOK, KeyboardInterrupt()])
        self.assertEqual(report.status, "interrupted")
        self.assertEqual(report.observations, 1)

    def test_storage_failure_stops(self):
        self.record.side_effect = StoreError("disk full")
        report, fetch = self.run_with([BOOK, NEXT])
        self.assertEqual(report.status, "aborted")
        self.assertEqual(fetch.call_count, 1)

    def test_invalid_config_prevents_get(self):
        fetch = Mock()
        for count, interval in [(121, 2), (2, 1), (120, 60)]:
            with self.assertRaises(FeedError):
                run_session(db="x", count=count, interval_seconds=interval, fetch=fetch)
        fetch.assert_not_called()

    def test_paper_cli_journal_no_overwrite(self):
        report, _ = self.run_with([BOOK, NEXT], strategy="cash", paper_config=CONFIG)
        with TemporaryDirectory() as directory, patch("nanotrade.__main__.run_session", return_value=report) as run:
            path = Path(directory) / "paper.json"
            args = ["paper", "--journal", str(path), "--fee-bps", "10", "--json"]
            with redirect_stdout(io.StringIO()) as out:
                self.assertEqual(main(args), 0)
                self.assertEqual(json.loads(out.getvalue())["status"], "completed")
            self.assertEqual(json.loads(path.read_text())["paper"]["final_equity"], "100")
            original = path.read_bytes()
            with redirect_stderr(io.StringIO()):
                self.assertEqual(main(args), 1)
            self.assertEqual(run.call_count, 1)
            self.assertEqual(path.read_bytes(), original)

    def test_journal_cannot_alias_database(self):
        with TemporaryDirectory() as directory, patch("nanotrade.__main__.run_session") as run:
            path = Path(directory) / "same.sqlite3"
            with redirect_stderr(io.StringIO()):
                self.assertEqual(main(["paper", "--journal", str(path), "--db", str(path),
                                       "--fee-bps", "10"]), 1)
            self.assertFalse(path.exists())
            run.assert_not_called()

    def test_cash_paper_no_real_execution(self):
        report, _ = self.run_with([BOOK, NEXT], strategy="cash", paper_config=CONFIG)
        self.assertEqual(report.paper.final_equity, D(100))
        self.assertEqual(report.paper.fills, ())
