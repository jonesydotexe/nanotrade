"""Bounded public GBP monitoring and offline descriptive spread analysis."""
from decimal import Decimal, ROUND_CEILING, localcontext
from pathlib import Path
import json
import time
from .feed import FeedError, symbol_code
from .scanner import collect_scan, number, SCHEMA
from .safejson import loads

MONITOR_SCHEMA = "nanotrade-monitor-v1"
MAX_BYTES = 2_000_000
MAX_ROUNDS = 12
MAX_MARKETS = 500


def _timestamp(value):
    if type(value) is not int or not 1 <= value <= 253402300799999:
        raise FeedError("invalid monitoring timestamp")
    return value


def _scan(scan, now):
    # Validate the exact v1.1 scan sub-record, without accepting objects.
    if not isinstance(scan, list) or len(scan) != 5 or scan[:2] != [SCHEMA, "UK"]:
        raise FeedError("invalid UK monitoring scan")
    capture, stamp = map(_timestamp, scan[2:4])
    if capture > now + 5000 or not -5000 <= capture - stamp <= 60_000:
        raise FeedError("inconsistent monitoring timestamps")
    rows = scan[4]
    if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_MARKETS:
        raise FeedError("invalid monitoring row count")
    seen = set()
    result = {}
    for row in rows:
        if not isinstance(row, list) or len(row) != 10:
            raise FeedError("invalid monitoring row")
        symbol, bs, qs, mb, xb, mq, bid, ask, volume, depth = row
        if (not isinstance(symbol, str) or symbol_code(symbol) != symbol
                or not symbol.endswith("-GBP") or symbol in seen):
            raise FeedError("invalid or duplicate monitor market")
        seen.add(symbol)
        bs, qs, mb, xb, mq = map(number, (bs, qs, mb, xb, mq))
        if bs > xb or mb > xb:
            raise FeedError("inconsistent monitoring constraints")
        if depth is not None:
            # Monitoring deliberately uses tickers only, not order-book calls.
            raise FeedError("unexpected depth in ticker-only monitor")
        if bid is None and ask is None and volume is None:
            result[symbol] = None
            continue
        bid, ask = map(number, (bid, ask))
        if bid >= ask:
            raise FeedError("invalid monitoring quote")
        if volume is not None:
            number(volume, zero=True)
        with localcontext() as ctx:
            ctx.prec = 100
            # Hundredths of a basis point rounded up, as in scanner.
            result[symbol] = int(((ask-bid)*2_000_000/(ask+bid)).to_integral_value(rounding=ROUND_CEILING))
    return capture, stamp, result


def validate_monitor(data, *, now_ms=None):
    now = int(time.time()*1000) if now_ms is None else now_ms
    if (not isinstance(data, list) or len(data) != 3 or
            data[:2] != [MONITOR_SCHEMA, "UK"] or not isinstance(data[2], list) or
            not 2 <= len(data[2]) <= MAX_ROUNDS):
        raise FeedError("expected 2–12 UK monitor scans")
    frames = [_scan(scan, now) for scan in data[2]]
    for previous, current in zip(frames, frames[1:]):
        if current[0] <= previous[0] or current[1] <= previous[1]:
            raise FeedError("duplicate or out-of-order monitoring timestamps")
    if len(set().union(*(set(f[2]) for f in frames))) > MAX_MARKETS:
        raise FeedError("too many distinct monitor markets")
    return frames


def collect_monitor(count=3, interval_seconds=10, *, scan=collect_scan,
                    sleep=time.sleep, clock=time.time):
    if type(count) is not int or not 2 <= count <= MAX_ROUNDS:
        raise FeedError("monitor count must be 2–12")
    if type(interval_seconds) is not int or not 5 <= interval_seconds <= 60:
        raise FeedError("monitor interval must be 5–60 seconds")
    data = [MONITOR_SCHEMA, "UK", []]
    # At most 24 public requests. Each scan already spaces the two GETs.
    for i in range(count):
        if i:
            sleep(interval_seconds)
        item = scan(0)
        current = _scan(item, int(clock()*1000))
        if data[2]:
            previous = data[2][-1]
            if current[0] <= previous[2] or current[1] <= previous[3]:
                raise FeedError("duplicate or out-of-order monitoring timestamps")
        data[2].append(item)
    validate_monitor(data, now_ms=int(clock()*1000))
    if len(json.dumps(data).encode("utf-8")) > MAX_BYTES:
        raise FeedError("monitor export exceeds size limit")
    return data


def load_monitor(path):
    try:
        with Path(path).open("rb") as handle:
            raw = handle.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise FeedError("monitor file exceeds size limit")
        data = loads(raw)
    except (OSError, ValueError, UnicodeError) as exc:
        raise FeedError("could not read valid monitor JSON") from exc
    return data


def _bps(value):
    return None if value is None else f"{value//100}.{value%100:02d}"


def summarize_monitor(data, *, now_ms=None):
    frames = validate_monitor(data, now_ms=now_ms)
    symbols = sorted(set().union(*(set(f[2]) for f in frames)))
    markets = []
    for symbol in symbols:
        series = [(stamp, quotes.get(symbol)) for _, stamp, quotes in frames]
        vals = sorted(v for _, v in series if v is not None)
        times = [stamp for stamp, v in series if v is not None]
        n = len(vals)
        mid = (vals[(n-1)//2]+vals[n//2]+1)//2 if n else None
        markets.append({
            "symbol": symbol, "quoted": n, "rounds": len(frames),
            "latest_bps": _bps(series[-1][1]),
            "median_bps": _bps(mid),
            "p90_bps": _bps(vals[(9*n+9)//10-1] if n else None),
            "min_bps": _bps(vals[0] if n else None),
            "max_bps": _bps(vals[-1] if n else None),
            "max_observed_gap_ms": max((b-a for a,b in zip(times,times[1:])), default=None),
            "series": [[stamp, _bps(v)] for stamp,v in series],
        })
    return {"schema": MONITOR_SCHEMA, "region": "UK", "rounds": len(frames),
            "first_ticker_ms": frames[0][1], "last_ticker_ms": frames[-1][1],
            "markets": markets}
