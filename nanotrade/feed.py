"""Strict, public-only Revolut X REST market snapshots."""
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .safejson import loads

ORIGIN = "https://revx.revolut.com/api"
MAX_BYTES = 1_048_576


class FeedError(Exception):
    """Market data was unavailable or failed validation."""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


@dataclass(frozen=True)
class Level:
    price: Decimal
    quantity: Decimal


@dataclass(frozen=True)
class OrderBook:
    symbol: str
    region: str
    timestamp_ms: int
    bids: tuple[Level, ...]
    asks: tuple[Level, ...]

    @property
    def spread(self):
        return self.asks[0].price - self.bids[0].price

    @property
    def midpoint(self):
        return (self.asks[0].price + self.bids[0].price) / 2

    @property
    def spread_bps(self):
        return self.spread / self.midpoint * 10000


def symbol_code(symbol):
    if not isinstance(symbol, str):
        raise FeedError("invalid symbol")
    # Single-letter asset codes exist; validate raw ASCII before normalization.
    if not re.fullmatch(r"[A-Za-z0-9]{1,12}[-/][A-Za-z0-9]{1,12}", symbol):
        raise FeedError("expected a symbol such as BTC-GBP")
    return symbol.upper().replace("/", "-")


def positive_decimal(value):
    if not isinstance(value, str) or len(value) > 80:
        raise FeedError("invalid decimal string")
    try:
        result = Decimal(value)
    except InvalidOperation as exc:
        raise FeedError("invalid decimal") from exc
    if not result.is_finite() or not Decimal("1e-20") <= result <= Decimal("1e20"):
        raise FeedError("decimal outside accepted range")
    return result


def _levels(items, descending):
    if not isinstance(items, list) or not 1 <= len(items) <= 50:
        raise FeedError("missing or invalid order-book levels")
    try:
        if any(not isinstance(item, dict) for item in items):
            raise FeedError("invalid order-book level")
        levels = tuple(Level(positive_decimal(item["price"]),
                             positive_decimal(item["quantity"])) for item in items)
    except KeyError as exc:
        raise FeedError("incomplete order-book level") from exc
    prices = [level.price for level in levels]
    if prices != sorted(set(prices), reverse=descending):
        raise FeedError("unexpected price order or duplicate price")
    return levels


def parse_order_book(payload, symbol="BTC-GBP", *, now_ms=None, max_age_ms=60_000):
    symbol = symbol_code(symbol)
    try:
        data, metadata = payload["data"], payload["metadata"]
        timestamp = metadata["timestamp"]
        if metadata["region"] != "UK":
            raise FeedError("unexpected exchange region")
        if type(timestamp) is not int or not 1 <= timestamp <= 253402300799999:
            raise FeedError("invalid timestamp")
        now_ms = int(time.time() * 1000) if now_ms is None else now_ms
        if not -5000 <= now_ms - timestamp <= max_age_ms:
            raise FeedError("snapshot too old or timestamp in future")
        bids = _levels(data["bids"], True)
        asks = _levels(data["asks"], False)
        if bids[0].price >= asks[0].price:
            raise FeedError("crossed or locked order book")
    except (KeyError, TypeError) as exc:
        raise FeedError("invalid snapshot structure") from exc
    return OrderBook(symbol, "UK", timestamp, bids, asks)


def fetch_order_book(symbol="BTC-GBP", limit=5):
    """Perform one GET; no background polling, credentials, or retry loop."""
    symbol = symbol_code(symbol)
    if type(limit) is not int or not 1 <= limit <= 50:
        raise FeedError("limit must be 1–50")
    url = f"{ORIGIN}/2.0/public/order-book/{symbol}?" + urlencode(
        {"limit": limit, "region": "UK"})
    req = Request(url, headers={"Accept": "application/json",
                                "User-Agent": "nanotrade/1.2.0"}, method="GET")
    try:
        with build_opener(NoRedirect()).open(req, timeout=10) as response:
            body = response.read(MAX_BYTES + 1)
        if len(body) > MAX_BYTES:
            raise FeedError("response exceeds safety limit")
        payload = loads(body)
    except HTTPError as exc:
        if exc.code == 429:
            raise FeedError("rate limited; wait before retrying manually") from exc
        raise FeedError(f"exchange returned HTTP {exc.code}") from exc
    except (URLError, TimeoutError, OSError, UnicodeError, ValueError) as exc:
        raise FeedError("could not retrieve valid JSON market data") from exc
    return parse_order_book(payload, symbol)
