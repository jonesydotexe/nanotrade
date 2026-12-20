"""Regression tests for v0.8 untrusted-data and workflow boundaries."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from nanotrade.__main__ import main
from nanotrade.backtest import SimulationError, decimal_parameter
from nanotrade.feed import FeedError, fetch_order_book, MAX_BYTES
from nanotrade.journal import JournalError, load_journal
from nanotrade.safejson import loads
from nanotrade.store import StoreError, record_snapshot, read_history
from test_journal_quality import BOOK, report


class SecurityTests(unittest.TestCase):
    def test_strict_json_rejects_ambiguous_and_pathological_input(self):
        for data in ('{"x":1,"x":2}', '{"x":NaN}', '{"x":Infinity}', '{"x":1e9999}',
                     "[" * 3000 + "]" * 3000, "1" * 129):
            with self.subTest(data=data[:40]), self.assertRaises(ValueError):
                loads(data)
        self.assertEqual(loads('{"x":1,"y":[true,null]}'), {"x":1,"y":[True,None]})

    def test_feed_rejects_invalid_json_and_size(self):
        for data in (b'{"data":1,"data":2}', b'[' * 3000,
                     b'x' * (MAX_BYTES+1)):
            with self.subTest(data=data[:40]), patch("nanotrade.feed.build_opener") as opener:
                opener.return_value.open.return_value.__enter__.return_value.read.return_value = data
                with self.assertRaises(FeedError):
                    fetch_order_book()
                self.assertEqual(opener.return_value.open.call_count, 1)

    def test_invalid_journal_is_controlled_failure(self):
        with TemporaryDirectory() as path:
            p = Path(path)/"journal.json"
            for data in ('{"mode":"paper","mode":"paper"}', "["*3000, "x"*2_000_001):
                p.write_text(data)
                with self.assertRaises(JournalError):
                    load_journal(p)
            fixture = report()
            fixture["paper"]["points"][0]["units"] = "0e-999999999"
            p.write_text(json.dumps(fixture))
            with self.assertRaises(JournalError):
                load_journal(p)

    def test_oversized_db_payload_rejected_without_overwriting(self):
        with TemporaryDirectory() as path:
            p = Path(path)/"local.sqlite3"
            record_snapshot(p, BOOK)
            with sqlite3.connect(p) as db:
                db.execute("UPDATE snapshots SET payload = ?", ("x"*(MAX_BYTES+1),))
            with self.assertRaises(StoreError):
                read_history(p)
            with self.assertRaises(StoreError):
                record_snapshot(p, BOOK)

    def test_parameters_reject_extreme_exponent(self):
        from decimal import Decimal
        with self.assertRaises(SimulationError):
            decimal_parameter("0e-999999999", minimum=Decimal(0), maximum=Decimal(1), label="fee")

    @unittest.skipUnless(os.name == "posix", "POSIX mode bits only")
    def test_journal_created_owner_only(self):
        with TemporaryDirectory() as path:
            p = Path(path)/"private.json"
            with patch("nanotrade.__main__.run_session") as run, redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                run.return_value.status = "completed"
                run.return_value.as_dict.return_value = {"mode":"paper"}
                self.assertEqual(main(["paper","--fee-bps","10","--journal",str(p),"--json"]), 0)
            self.assertEqual(stat.S_IMODE(p.stat().st_mode), 0o600)

    def test_workflows_are_read_only_and_pin_actions(self):
        root = Path(__file__).resolve().parents[1]/".github/workflows"
        for file in root.glob("*.yml"):
            source = file.read_text()
            self.assertIn("permissions:\n  contents: read", source)
            self.assertIn("persist-credentials: false", source)
            self.assertNotIn("pull_request_target:", source)
            for ref in re.findall(r"uses:\s+\S+@(\S+)", source):
                self.assertRegex(ref, r"^[a-f0-9]{40}$")
