from contextlib import redirect_stdout
from decimal import Decimal
import io
import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from nanotrade.feed import FeedError, Level, OrderBook, MAX_BYTES
from nanotrade.scanner import (catalogue, ticker_rows, collect_scan, get_public,
                               PAIR_PATH, TICKER_PATH, number, depth_summary)
from nanotrade.__main__ import main

NOW = 1767268800000
PAIR = dict(base="BTC", quote="GBP", base_step="0.0000001", quote_step="0.01",
            min_order_size="0.00001", max_order_size="100", min_order_size_quote="0.1", status="active")
QUOTE = dict(symbol="BTC/GBP", bid="49990", ask="50000", quote_volume_24h="0", region="UK")
PAIRS = {"BTC/GBP":PAIR, "ETH/GBP":{**PAIR,"base":"ETH","status":"inactive"},
         "SOL/USD":{**PAIR,"base":"SOL","quote":"USD"}}


class ScannerTests(unittest.TestCase):
    def test_configuration_constrains_active_gbp(self):
        self.assertEqual(list(catalogue(PAIRS)),["BTC-GBP"])
        for field,value in (("base","EVIL"),("min_order_size","-1"),("min_order_size_quote","0"),
                            ("max_order_size","0.000001"),("status","unknown"),("quote_step","1e-20")):
            with self.subTest(field=field), self.assertRaises(FeedError):
                catalogue({"BTC/GBP":{**PAIR,field:value}})
        with self.assertRaises(FeedError):
            catalogue({"BTC/GBP":PAIR,"BTC-GBP":PAIR})

    def test_tickers_region_timestamp_and_crossing(self):
        pairs=catalogue(PAIRS)
        payload={"data":[QUOTE],"metadata":{"timestamp":NOW}}
        self.assertEqual(ticker_rows(payload,pairs,NOW)[1]["BTC-GBP"],["49990","50000","0"])
        for row in [{**QUOTE,"region":"EEA"},{**QUOTE,"bid":"50000"},{**QUOTE,"ask":"NaN"}]:
            with self.subTest(row=row), self.assertRaises(FeedError):
                ticker_rows({**payload,"data":[row]},pairs,NOW)
        with self.assertRaises(FeedError):
            ticker_rows({**payload,"data":[QUOTE,QUOTE]},pairs,NOW)
        with self.assertRaises(FeedError):
            ticker_rows(payload,pairs,NOW+60001)
        self.assertEqual(ticker_rows({**payload,"data":[{**QUOTE,"ask":None}]},pairs,NOW)[1]["BTC-GBP"],[None,None,None])

    def test_short_asset_codes_join_without_losing_constraints(self):
        pairs = {"W/GBP": {**PAIR, "base": "W"},
                 "S/GBP": {**PAIR, "base": "S"}}
        rows = [{**QUOTE, "symbol": "W/GBP"}, {**QUOTE, "symbol": "S-GBP"},
                {**QUOTE, "symbol": "W/USD"}]
        data = collect_scan(0, get=lambda path: pairs if path == PAIR_PATH else
                            {"data": rows, "metadata": {"timestamp": NOW}},
                            sleep=lambda _: None, clock=lambda: NOW / 1000)
        self.assertEqual([row[0] for row in data[4]], ["S-GBP", "W-GBP"])
        self.assertTrue(all(row[6:9] == ["49990", "50000", "0"] for row in data[4]))
        bad = {"W/GBP": {**PAIR, "base": "W"}, "W-GBP": {**PAIR, "base": "W"}}
        with self.assertRaisesRegex(FeedError, "pair configuration: .*duplicate"):
            collect_scan(0, get=lambda _: bad)
        with self.assertRaisesRegex(FeedError, "public tickers: unsupported ticker identifier"):
            collect_scan(0, get=lambda path: pairs if path == PAIR_PATH else
                         {"data": [{**QUOTE, "symbol": "../bad"}], "metadata": {"timestamp": NOW}},
                         sleep=lambda _: None, clock=lambda: NOW / 1000)

    def test_bounded_collection_and_array_only_export(self):
        calls=[]
        def get(path):
            calls.append(path)
            return PAIRS if path==PAIR_PATH else {"data":[QUOTE],"metadata":{"timestamp":NOW}}
        def fetch(symbol,limit):
            calls.append((symbol,limit))
            return OrderBook(symbol,"UK",NOW,(Level(Decimal("49990"),Decimal("0.01")),),
                             (Level(Decimal("50000"),Decimal("0.01")),))
        result=collect_scan(3,get=get,fetch=fetch,sleep=lambda n:calls.append(n),clock=lambda:NOW/1000)
        self.assertEqual(calls,[PAIR_PATH,1.1,TICKER_PATH,1.1,("BTC-GBP",5)])
        self.assertEqual(result[:4],["nanotrade-scan-v1","UK",NOW,NOW])
        self.assertEqual(result[4][0][6:],["49990","50000","0",[NOW,"499.90","500.00"]])
        self.assertEqual(json.loads(json.dumps(result)),result)
        with self.assertRaises(FeedError):
            collect_scan(6,get=get,fetch=fetch)
        self.assertEqual(len(calls),5)
        with self.assertRaises(FeedError):
            collect_scan(1,get=get,fetch=lambda symbol,limit:OrderBook(symbol,"EEA",NOW,(),()),sleep=lambda n:None,clock=lambda:NOW/1000)

    def test_missing_quote_is_not_eligible_and_not_fetched(self):
        data=collect_scan(3,get=lambda p:PAIRS if p==PAIR_PATH else {"data":[],"metadata":{"timestamp":NOW}},
                         fetch=lambda *_:self.fail("unexpected fetch"),sleep=lambda _:None,clock=lambda:NOW/1000)
        self.assertEqual(data[4][0][6:],[None,None,None,None])

    def test_fixed_public_get_and_failure(self):
        with self.assertRaises(FeedError):
            get_public("/1.0/orders")
        with patch("nanotrade.scanner.build_opener") as mock:
            call=mock.return_value.open
            call.return_value.__enter__.return_value.read.return_value=b'{"a":1}'
            self.assertEqual(get_public(PAIR_PATH),{"a":1})
            req=call.call_args.args[0]
            self.assertEqual(req.get_method(),"GET")
            self.assertEqual(req.full_url,"https://revx.revolut.com/api"+PAIR_PATH)
            self.assertEqual(set(k.lower() for k,v in req.header_items()),{"accept","user-agent"})
            for raw in (b'{"a":1,"a":2}',b"x"*(MAX_BYTES+1),b"["*10000):
                call.return_value.__enter__.return_value.read.return_value=raw
                with self.assertRaises(FeedError):
                    get_public(TICKER_PATH)
            call.side_effect=HTTPError("https://revx.revolut.com",429,"rate limit",{},None)
            before=call.call_count
            with self.assertRaisesRegex(FeedError,"rate limited"):
                get_public(TICKER_PATH)
            self.assertEqual(call.call_count,before+1)

    def test_cli_export_has_no_budget_or_private_data(self):
        sample=["nanotrade-scan-v1","UK",NOW,NOW,[]]
        with patch("nanotrade.__main__.collect_scan",return_value=sample) as collect, redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(["scan","--depth-books","0"]),0)
        self.assertEqual(json.loads(out.getvalue()),sample)
        collect.assert_called_once_with(0)
