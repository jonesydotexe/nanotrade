from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from decimal import Decimal
import io
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from nanotrade.__main__ import main
from nanotrade.feed import Level, OrderBook
from nanotrade.store import StoreError, record_snapshot, read_history

BOOK = OrderBook("BTC-GBP", "UK", 1785313433816,
                 (Level(Decimal("100.00"), Decimal("0.1")),),
                 (Level(Decimal("101.00"), Decimal("0.2")),))


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "data/market.sqlite3"

    def test_roundtrip(self):
        self.assertTrue(record_snapshot(self.db, BOOK))
        self.assertEqual(read_history(self.db), [BOOK])

    def test_identical_duplicate_is_noop(self):
        record_snapshot(self.db, BOOK)
        self.assertFalse(record_snapshot(self.db, BOOK))
        self.assertEqual(len(read_history(self.db)), 1)

    def test_equivalent_decimal_duplicates_are_noop(self):
        record_snapshot(self.db, BOOK)
        equivalent = replace(BOOK, bids=(Level(Decimal("100"), Decimal("0.10")),))
        self.assertFalse(record_snapshot(self.db, equivalent))

    def test_conflicting_duplicate_does_not_mutate(self):
        record_snapshot(self.db, BOOK)
        conflict = replace(BOOK, bids=(Level(Decimal("99"), Decimal("0.1")),))
        with self.assertRaises(StoreError):
            record_snapshot(self.db, conflict)
        self.assertEqual(read_history(self.db), [BOOK])

    def test_latest_first_limits_and_symbols(self):
        second = replace(BOOK, timestamp_ms=BOOK.timestamp_ms + 1000)
        other = replace(BOOK, symbol="ETH-GBP")
        for book in (second, BOOK, other):
            record_snapshot(self.db, book)
        self.assertEqual(read_history(self.db), [second, BOOK])
        self.assertEqual(read_history(self.db, limit=1), [second])
        self.assertEqual(read_history(self.db, "ETH-GBP"), [other])

    def test_history_missing_does_not_create_db(self):
        with self.assertRaises(StoreError):
            read_history(self.db)
        self.assertFalse(self.db.exists())

    def test_unrelated_database_not_modified(self):
        self.db.parent.mkdir()
        with sqlite3.connect(self.db) as conn:
            conn.execute("CREATE TABLE unrelated (id INTEGER)")
        with self.assertRaises(StoreError):
            record_snapshot(self.db, BOOK)
        with sqlite3.connect(self.db) as conn:
            self.assertEqual(conn.execute("SELECT name FROM sqlite_master").fetchall(),
                             [("unrelated",)])

    def test_invalid_snapshot_before_db_creation(self):
        with self.assertRaises(StoreError):
            record_snapshot(self.db, replace(BOOK, region="EEA"))
        self.assertFalse(self.db.exists())

    def test_database_schema_version_rejected(self):
        record_snapshot(self.db, BOOK)
        with sqlite3.connect(self.db) as conn:
            conn.execute("PRAGMA user_version = 999")
        with self.assertRaises(StoreError):
            read_history(self.db)

    def test_record_cli_then_offline_history(self):
        path = str(self.db)
        with patch("nanotrade.__main__.fetch_order_book", return_value=BOOK) as fetch:
            with redirect_stdout(io.StringIO()) as output:
                self.assertEqual(main(["record", "--db", path, "--json"]), 0)
                self.assertTrue(json.loads(output.getvalue())["recorded"])
            self.assertEqual(fetch.call_count, 1)
        with patch("nanotrade.__main__.fetch_order_book") as fetch:
            with redirect_stdout(io.StringIO()) as output:
                self.assertEqual(main(["history", "--db", path, "--json"]), 0)
                self.assertEqual(json.loads(output.getvalue())[0]["best_bid"], "100.00")
            fetch.assert_not_called()

    def test_history_corruption_detected(self):
        record_snapshot(self.db, BOOK)
        with sqlite3.connect(self.db) as conn:
            conn.execute("UPDATE snapshots SET payload = '{}'")
        with self.assertRaises(StoreError):
            read_history(self.db)

    def test_missing_history_cli_error(self):
        with redirect_stderr(io.StringIO()):
            self.assertEqual(main(["history", "--db", str(self.db)]), 1)
