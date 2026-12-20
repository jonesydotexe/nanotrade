"""Local, immutable snapshots in a versioned SQLite database."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import time

from .safejson import loads
from .feed import MAX_BYTES, FeedError, OrderBook, parse_order_book, symbol_code

SCHEMA_VERSION = 1
APPLICATION_ID = 0x4E414E4F  # NANO
DEFAULT_DB = Path("data/market.sqlite3")


class StoreError(Exception):
    """Local market history could not be read or written."""


def _serialize(book):
    def levels(items):
        return [{"price": str(x.price), "quantity": str(x.quantity)}
                for x in items]
    return json.dumps({
        "data": {"bids": levels(book.bids), "asks": levels(book.asks)},
        "metadata": {"region": book.region, "timestamp": book.timestamp_ms},
    }, separators=(",", ":"), sort_keys=True)


def _check_schema(conn, *, create=False):
    conn.execute("PRAGMA trusted_schema = OFF")
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    app = conn.execute("PRAGMA application_id").fetchone()[0]
    if version == SCHEMA_VERSION and app == APPLICATION_ID:
        return
    if not create or (version, app) != (0, 0):
        raise StoreError("not a supported NanoTrade snapshot database")
    tables = conn.execute(
        "SELECT name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'"
    ).fetchall()
    if tables:
        raise StoreError("refusing to initialize a nonempty unrelated database")
    conn.execute("""
        CREATE TABLE snapshots (
            symbol TEXT NOT NULL,
            region TEXT NOT NULL,
            timestamp_ms INTEGER NOT NULL,
            recorded_at_ms INTEGER NOT NULL,
            payload TEXT NOT NULL,
            PRIMARY KEY (symbol, region, timestamp_ms)
        ) WITHOUT ROWID
    """)
    conn.execute(f"PRAGMA application_id = {APPLICATION_ID}")
    conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


def record_snapshot(path, book):
    """Insert once. Identical duplicates are a no-op; conflicting data fails."""
    if not isinstance(book, OrderBook):
        raise StoreError("expected a validated order-book snapshot")
    try:
        payload = _serialize(book)
        parsed = parse_order_book(loads(payload), book.symbol,
                                  now_ms=book.timestamp_ms)
        if parsed != book:
            raise StoreError("snapshot does not round-trip")
        db = Path(path)
        db.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(db, timeout=5)) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            _check_schema(conn, create=True)
            key = (book.symbol, book.region, book.timestamp_ms)
            row = conn.execute("""
                SELECT CASE WHEN length(CAST(payload AS BLOB)) <= ? THEN payload END FROM snapshots
                WHERE symbol = ? AND region = ? AND timestamp_ms = ?
            """, (MAX_BYTES, *key)).fetchone()
            if row is not None:
                if row[0] is None:
                    raise StoreError("existing snapshot exceeds bounds")
                if row[0] != payload:
                    # Equivalent decimal formatting is not a market-data conflict.
                    try:
                        previous = parse_order_book(loads(row[0]), book.symbol,
                                                    now_ms=book.timestamp_ms)
                    except (FeedError, ValueError) as exc:
                        raise StoreError("invalid existing snapshot") from exc
                    if previous != book:
                        raise StoreError("conflicting snapshot for the same exchange timestamp")
                return False
            conn.execute("""
                INSERT INTO snapshots
                (symbol, region, timestamp_ms, recorded_at_ms, payload)
                VALUES (?, ?, ?, ?, ?)
            """, (*key, int(time.time() * 1000), payload))
            return True
    except (sqlite3.Error, OSError, FeedError, ValueError) as exc:
        raise StoreError(f"could not record snapshot: {exc}") from exc


def read_history(path, symbol="BTC-GBP", limit=20):
    """Read the most recent local observations without writing to the database."""
    if type(limit) is not int or not 1 <= limit <= 1000:
        raise StoreError("history limit must be 1–1000")
    symbol = symbol_code(symbol)
    try:
        uri = Path(path).resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True, timeout=5)) as conn:
            _check_schema(conn)
            rows = conn.execute("""
                SELECT timestamp_ms, CASE WHEN length(CAST(payload AS BLOB)) <= ? THEN payload END FROM snapshots
                WHERE symbol = ? AND region = 'UK'
                ORDER BY timestamp_ms DESC LIMIT ?
            """, (MAX_BYTES, symbol, limit)).fetchall()
        books = []
        for timestamp, payload in rows:
            if payload is None:
                raise StoreError("stored snapshot exceeds bounds")
            book = parse_order_book(loads(payload), symbol, now_ms=timestamp)
            if timestamp != book.timestamp_ms:
                raise StoreError("database timestamp does not match payload")
            books.append(book)
        return books
    except (sqlite3.Error, OSError, FeedError, ValueError, TypeError) as exc:
        raise StoreError(f"could not read history: {exc}") from exc
