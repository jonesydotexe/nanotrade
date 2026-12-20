from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from nanotrade.feed import FeedError
from nanotrade.monitor import (collect_monitor, validate_monitor, summarize_monitor,
                               load_monitor, MONITOR_SCHEMA, MAX_BYTES)
from nanotrade.__main__ import main

T = 1767268800000
PAIR = ["BTC-GBP","0.0000001","0.01","0.00001","100","0.1"]
ETH = ["ETH-GBP","0.0001","0.01","0.001","1000","0.1"]

def frame(i, bid="99", ask="100", eth=True):
    t=T+i*10000
    return ["nanotrade-scan-v1","UK",t,t,[
        PAIR+[bid,ask,"500",None],
        ETH+["49","50","100",None] if eth else ETH+[None,None,None,None]]]

def sample():
    return [MONITOR_SCHEMA,"UK",[frame(0),frame(1,"98","100",False),frame(2,"97","100")]]

class MonitorTests(unittest.TestCase):
    def test_stats_and_missing_quote(self):
        data=sample()
        result=summarize_monitor(data,now_ms=T+30000)
        btc,eth=result["markets"]
        self.assertEqual((btc["median_bps"],btc["p90_bps"],btc["latest_bps"]),("202.03","304.57","304.57"))
        self.assertEqual((eth["quoted"],eth["max_observed_gap_ms"],eth["series"][1][1]),(2,20000,None))
        self.assertEqual(btc["min_bps"],"100.51")
        self.assertEqual(eth["latest_bps"],"202.03")

    def test_capture_bounds_and_spacing(self):
        calls=[];frames=iter(sample()[2])
        out=collect_monitor(3,5,scan=lambda depth:(calls.append(depth),next(frames))[1],
                            sleep=calls.append,clock=lambda:(T+30000)/1000)
        self.assertEqual(out,sample())
        self.assertEqual(calls,[0,5,0,5,0])
        for n,interval in [(1,5),(13,5),(2,4),(2,61),(True,5)]:
            with self.assertRaises(FeedError):
                collect_monitor(n,interval,scan=lambda *_:self.fail("network reached"))
        def failed(_):
            raise FeedError("network error")
        with self.assertRaises(FeedError):
            collect_monitor(3,5,scan=failed,sleep=lambda _:self.fail("retried"))

    def test_invalid_and_out_of_order(self):
        for mutation in (
            lambda a:a[2].reverse(),
            lambda a:a[2].append(a[2][-1]),
            lambda a:a[2][0].__setitem__(1,"EEA"),
            lambda a:a[2][0][4].append(a[2][0][4][0]),
            lambda a:a[2][0][4][0].__setitem__(6,"100"),
            lambda a:a[2][0][4][0].__setitem__(9,[T,"1","1"]),
            lambda a:a[2][0][4][0].__setitem__(0,"$BTC-GBP"),
            lambda a:a[2][0][4][0].__setitem__(7,{}),
        ):
            data=sample();mutation(data)
            with self.assertRaises(FeedError):
                validate_monitor(data,now_ms=T+30000)

    def test_missing_latest_not_backfilled_and_list_changes(self):
        data=sample()
        data[2][-1][4].pop()
        eth=summarize_monitor(data,now_ms=T+30000)["markets"][1]
        self.assertIsNone(eth["latest_bps"])
        self.assertEqual(eth["quoted"],1)
        self.assertIsNone(eth["max_observed_gap_ms"])

    def test_cli_offline_and_bounded_file(self):
        with TemporaryDirectory() as td:
            p=Path(td)/"monitor.json";p.write_text(json.dumps(sample()))
            with redirect_stdout(io.StringIO()) as out:
                self.assertEqual(main(["spreads",str(p)]),0)
            self.assertEqual(json.loads(out.getvalue())["rounds"],3)
            p.write_bytes(b"x"*(MAX_BYTES+1))
            with self.assertRaises(FeedError):
                load_monitor(p)
        with patch("nanotrade.__main__.collect_monitor",return_value=sample()) as mock,redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(["monitor","--count","3","--interval","5"]),0)
            mock.assert_called_once_with(3,5)
            self.assertEqual(json.loads(out.getvalue()),sample())
