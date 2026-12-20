"""Bounded public-only GBP market catalogue and recorded quote export."""
from decimal import Decimal, ROUND_DOWN, localcontext
import re
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener
from .feed import ORIGIN, MAX_BYTES, FeedError, NoRedirect, fetch_order_book, symbol_code
from .safejson import loads

PAIR_PATH = "/1.0/public/configuration/pairs?region=UK"
TICKER_PATH = "/1.0/public/tickers?region=UK"
SCHEMA = "nanotrade-scan-v1"
MAX_ROWS = 500
MAX_DEPTH_BOOKS = 5
DECIMAL = re.compile(r"(?:0|[1-9][0-9]{0,23})(?:\.[0-9]{1,18})?", re.ASCII)


def number(raw, *, zero=False):
    if not isinstance(raw, str) or not DECIMAL.fullmatch(raw):
        raise FeedError("invalid scanner decimal")
    value = Decimal(raw)
    if value < 0 or (not zero and not value):
        raise FeedError("nonpositive scanner decimal")
    return value


def get_public(path):
    # The caller cannot provide arbitrary paths or destinations.
    if path not in (PAIR_PATH, TICKER_PATH):
        raise FeedError("unsupported scanner endpoint")
    req = Request(ORIGIN + path, method="GET",
                  headers={"Accept": "application/json", "User-Agent": "nanotrade/1.2.0"})
    try:
        with build_opener(NoRedirect()).open(req, timeout=10) as response:
            body = response.read(MAX_BYTES + 1)
        if len(body) > MAX_BYTES:
            raise FeedError("scanner response exceeds safety limit")
        return loads(body)
    except HTTPError as exc:
        if exc.code == 429:
            raise FeedError("rate limited; stop and wait before retrying manually") from exc
        raise FeedError(f"exchange returned HTTP {exc.code}") from exc
    except (URLError, OSError, TimeoutError, ValueError) as exc:
        raise FeedError("could not retrieve valid scanner JSON") from exc


def catalogue(payload):
    if not isinstance(payload, dict) or len(payload) > 3000:
        raise FeedError("invalid pair catalogue")
    result = {}
    for key, row in payload.items():
        if not isinstance(row, dict):
            raise FeedError("invalid pair configuration")
        if row.get("quote") != "GBP":
            continue
        try:
            symbol = symbol_code(key)
        except FeedError as exc:
            raise FeedError("unsupported GBP pair identifier in configuration") from exc
        if symbol != f"{row.get('base')}-GBP" or row.get("status") not in ("active", "inactive"):
            raise FeedError("inconsistent GBP pair")
        if row["status"] != "active":
            continue
        fields = [row.get(k) for k in ("base_step", "quote_step", "min_order_size",
                                       "max_order_size", "min_order_size_quote")]
        values = [number(v) for v in fields]
        if values[2] > values[3] or values[0] > values[3] or symbol in result:
            raise FeedError("inconsistent or duplicate GBP constraints")
        result[symbol] = fields
    if not 1 <= len(result) <= MAX_ROWS:
        raise FeedError("no bounded active GBP catalogue")
    return result


def ticker_rows(payload, pairs, now_ms):
    if not isinstance(payload, dict) or not isinstance(payload.get("metadata"), dict):
        raise FeedError("invalid ticker metadata")
    stamp = payload["metadata"].get("timestamp")
    if type(stamp) is not int or not -5000 <= now_ms - stamp <= 60_000:
        raise FeedError("stale or future ticker snapshot")
    rows = payload.get("data")
    if not isinstance(rows, list) or len(rows) > 3000:
        raise FeedError("invalid ticker collection")
    quotes = {}
    for row in rows:
        if not isinstance(row, dict):
            raise FeedError("invalid ticker row")
        try:
            symbol = symbol_code(row.get("symbol"))
        except FeedError as exc:
            raise FeedError("unsupported ticker identifier in public catalogue") from exc
        if symbol not in pairs:
            continue
        if row.get("region") != "UK" or symbol in quotes:
            raise FeedError("unexpected ticker region or duplicate ticker")
        # An exchange may omit quotes for a quiet market. Leave it unscored.
        if row.get("bid") is None or row.get("ask") is None:
            quotes[symbol] = [None, None, None]
            continue
        bid, ask = number(row["bid"]), number(row["ask"])
        if bid >= ask:
            raise FeedError("crossed or locked ticker")
        volume = row.get("quote_volume_24h")
        if volume is not None:
            number(volume, zero=True)
        quotes[symbol] = [row["bid"], row["ask"], volume]
    return stamp, quotes


def depth_summary(book):
    # Displayed top-N quote notional, not executable liquidity or a fill forecast.
    with localcontext() as ctx:
        ctx.prec = 100
        values = []
        for levels in (book.bids, book.asks):
            amount = sum((x.price * x.quantity for x in levels), Decimal(0))
            value = format(amount.quantize(Decimal("0.01"), rounding=ROUND_DOWN), "f")
            number(value, zero=True)
            values.append(value)
    return [book.timestamp_ms, *values]


def collect_scan(depth_books=3, *, get=get_public, fetch=fetch_order_book,
                 sleep=time.sleep, clock=time.time):
    if type(depth_books) is not int or not 0 <= depth_books <= MAX_DEPTH_BOOKS:
        raise FeedError("depth book count must be 0–5")
    try:
        pairs = catalogue(get(PAIR_PATH))
    except FeedError as exc:
        raise FeedError(f"pair configuration: {exc}") from exc
    sleep(1.1)
    try:
        stamp, quotes = ticker_rows(get(TICKER_PATH), pairs, int(clock() * 1000))
    except FeedError as exc:
        raise FeedError(f"public tickers: {exc}") from exc
    # Alphabetical sample, not a recommendation or opportunity ranking.
    selected = sorted(k for k, v in quotes.items() if v[0] is not None)[:depth_books]
    depth = {}
    for symbol in selected:
        sleep(1.1)
        try:
            book = fetch(symbol, 5)
        except FeedError as exc:
            raise FeedError(f"sampled order book {symbol}: {exc}") from exc
        if (book.symbol != symbol or book.region != "UK"
                or abs(book.timestamp_ms - stamp) > 60_000):
            raise FeedError("inconsistent or too-distant depth snapshot")
        depth[symbol] = depth_summary(book)
    end = int(clock() * 1000)
    if not -5000 <= end - stamp <= 60_000:
        raise FeedError("scan collection exceeded 60-second freshness window")
    rows = [[k, *pairs[k], *quotes.get(k, [None, None, None]), depth.get(k)] for k in sorted(pairs)]
    # Arrays only: no ambiguous duplicate object keys in the browser import format.
    return [SCHEMA, "UK", end, stamp, rows]
