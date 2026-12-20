from contextlib import redirect_stdout
from dataclasses import replace
from decimal import Decimal
import copy
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from nanotrade.__main__ import main
from nanotrade.feed import Level, OrderBook
from nanotrade.journal import JournalError, journal_summary, load_journal, validate_journal
from nanotrade.quality import summarize_quality
from nanotrade.session import run_session
from nanotrade.store import record_snapshot

D=Decimal
T=1785313433816
BOOK=OrderBook("BTC-GBP","UK",T,(Level(D(99),D(1)),),(Level(D(100),D(1)),))
NEXT=replace(BOOK,timestamp_ms=T+10000)
THIRD=replace(BOOK,timestamp_ms=T+40000)
CONFIG=dict(initial_cash="100",fee_bps="10",quantity_step="0.01",max_execution_gap_ms=300000)


def report():
    session=run_session(db="unused",count=3,strategy="buy-hold",
                        paper_config=CONFIG,fetch=Mock(side_effect=[BOOK,NEXT,THIRD]),
                        record=Mock(return_value=True),sleep=Mock())
    return json.loads(json.dumps(session.as_dict(),default=str))


class JournalQualityTests(unittest.TestCase):
    def test_current_and_legacy_journal(self):
        data=report()
        self.assertEqual(data["schema_version"],1)
        self.assertEqual(journal_summary(data)["virtual_result"]["fills"],1)
        del data["schema_version"]
        self.assertEqual(validate_journal(data),data)

    def test_reject_corruption(self):
        for key,value in (("final_equity","500"),("total_fees","0"),
                          ("return_pct","100"),("max_drawdown_pct","0")):
            data=report()
            data["paper"][key]=value
            with self.subTest(key=key):
                with self.assertRaises(JournalError):
                    validate_journal(data)

    def test_reject_inconsistent_status_and_timestamp(self):
        data=report()
        data["attempted"]=2
        with self.assertRaises(JournalError):
            validate_journal(data)
        data=report()
        data["paper"]["points"][1]["timestamp_ms"]=T
        with self.assertRaises(JournalError):
            validate_journal(data)

    def test_partial_journal_without_result(self):
        data=report()
        data.update(status="aborted", error="offline", attempted=1, observations=0,
                    inserted=0, duplicates=0, paper=None)
        self.assertIsNone(journal_summary(data)["virtual_result"])

    def test_journal_cli_is_offline(self):
        with TemporaryDirectory() as temp:
            path=Path(temp)/"journal.json"
            path.write_text(json.dumps(report()))
            with patch("nanotrade.__main__.fetch_order_book") as fetch, redirect_stdout(io.StringIO()) as out:
                self.assertEqual(main(["journal",str(path),"--json"]),0)
                self.assertEqual(json.loads(out.getvalue())["status"],"completed")
                fetch.assert_not_called()

    def test_quality_gap_summary(self):
        q=summarize_quality([BOOK,NEXT,THIRD],max_gap_seconds=20)
        self.assertEqual(q["observations"],3)
        self.assertEqual(q["median_gap_seconds"],D(20))
        self.assertEqual(q["max_gap_seconds"],D(30))
        self.assertEqual(q["gaps_over_threshold"],1)

    def test_single_snapshot_has_no_gap(self):
        self.assertIsNone(summarize_quality([BOOK],max_gap_seconds=20)["median_gap_seconds"])

    def test_quality_cli(self):
        with TemporaryDirectory() as temp:
            db=Path(temp)/"history.sqlite3"
            for book in (BOOK,NEXT,THIRD):
                record_snapshot(db,book)
            with redirect_stdout(io.StringIO()) as out:
                self.assertEqual(main(["quality","--db",str(db),"--json"]),0)
                self.assertEqual(json.loads(out.getvalue())["observations"],3)
