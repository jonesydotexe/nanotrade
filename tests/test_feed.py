import copy
from decimal import Decimal
import io
import json
import unittest
from unittest.mock import patch
from contextlib import redirect_stdout, redirect_stderr

from nanotrade.feed import FeedError, parse_order_book, fetch_order_book, symbol_code
from nanotrade.__main__ import main

NOW = 1_785_313_433_816
FIXTURE = {"data": {
    "bids": [{"price": "100.00", "quantity": "0.4"},
             {"price": "99.00", "quantity": "0.5"}],
    "asks": [{"price": "101.00", "quantity": "0.2"},
             {"price": "102.00", "quantity": "0.1"}]},
    "metadata": {"timestamp": NOW, "region": "UK"}}


class FeedTests(unittest.TestCase):
    def test_snapshot(self):
        book = parse_order_book(FIXTURE, now_ms=NOW)
        self.assertEqual(book.midpoint, Decimal("100.50"))
        self.assertEqual(book.spread, Decimal("1.00"))

    def test_regions_and_timestamps(self):
        for key, value in [("region", "EEA"), ("timestamp", NOW-60001),
                           ("timestamp", NOW+5001), ("timestamp", "123")]:
            with self.subTest(key=key, value=value):
                data = copy.deepcopy(FIXTURE)
                data["metadata"][key] = value
                with self.assertRaises(FeedError):
                    parse_order_book(data, now_ms=NOW)

    def test_invalid_prices_and_ordering(self):
        for price in ["NaN", "-1", "0", "103", "1e1000000", 101]:
            with self.subTest(price=price):
                data = copy.deepcopy(FIXTURE)
                data["data"]["bids"][0]["price"] = price
                with self.assertRaises(FeedError):
                    parse_order_book(data, now_ms=NOW)

    def test_no_missing_or_empty_book(self):
        for data in [None, {}, {"data": None, "metadata": FIXTURE["metadata"]}]:
            with self.assertRaises(FeedError):
                parse_order_book(data, now_ms=NOW)

    def test_public_get_only(self):
        with patch("nanotrade.feed.build_opener") as opener, patch(
            "nanotrade.feed.time.time", return_value=NOW/1000
        ):
            response = opener.return_value.open.return_value.__enter__.return_value
            response.read.return_value = json.dumps(FIXTURE).encode()
            self.assertEqual(fetch_order_book().region, "UK")
            request = opener.return_value.open.call_args.args[0]
            self.assertEqual(request.get_method(), "GET")
            self.assertEqual(request.full_url,
                "https://revx.revolut.com/api/2.0/public/order-book/BTC-GBP?limit=5&region=UK")
            self.assertNotIn("Authorization", request.headers)

    def test_single_letter_ascii_symbol_and_strict_separator(self):
        self.assertEqual(symbol_code("w/gbp"), "W-GBP")
        self.assertEqual(symbol_code("S-GBP"), "S-GBP")
        self.assertEqual(parse_order_book(FIXTURE, "W-GBP", now_ms=NOW).symbol, "W-GBP")
        for bad in ("ß-GBP", "$BTC-GBP", "W-GBP\n", "W/GBP/extra", "../W-GBP", "-GBP",
                    "W GBP", "W%2FGBP", "ABCDEFGHIJKLM-GBP"):
            with self.subTest(bad=bad), self.assertRaises(FeedError):
                symbol_code(bad)

    def test_rejects_path_injection(self):
        with patch("nanotrade.feed.build_opener") as opener:
            with self.assertRaises(FeedError):
                fetch_order_book("../order")
            opener.assert_not_called()

    def test_cli_json(self):
        book = parse_order_book(FIXTURE, now_ms=NOW)
        with patch("nanotrade.__main__.fetch_order_book", return_value=book), redirect_stdout(io.StringIO()) as output:
            self.assertEqual(main(["orderbook", "--json"]), 0)
            self.assertEqual(json.loads(output.getvalue())["best_bid"], "100.00")

    def test_cli_error(self):
        with patch("nanotrade.__main__.fetch_order_book", side_effect=FeedError("offline")), redirect_stderr(io.StringIO()):
            self.assertEqual(main(["orderbook"]), 1)
