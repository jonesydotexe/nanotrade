"""Bounded foreground public-data collection and virtual paper sessions."""
from dataclasses import asdict, dataclass
from decimal import Decimal
import time

from .backtest import Result, SimulationError, ZERO, decimal_parameter, simulate
from .feed import FeedError, fetch_order_book, symbol_code
from .store import StoreError, record_snapshot
from .strategies import STRATEGIES, make_policy

MAX_COUNT = 120
MAX_NOMINAL_SECONDS = 900


@dataclass(frozen=True)
class SessionReport:
    mode: str
    symbol: str
    status: str
    error: str | None
    requested: int
    attempted: int
    observations: int
    inserted: int
    duplicates: int
    interval_seconds: int
    paper: Result | None
    strategy: str | None
    assumptions: dict | None

    def as_dict(self):
        return {"schema_version": 1, **asdict(self)}


def validate_collection(symbol, count, interval_seconds, limit):
    symbol = symbol_code(symbol)
    if type(count) is not int or not 1 <= count <= MAX_COUNT:
        raise FeedError(f"count must be 1–{MAX_COUNT}")
    if type(interval_seconds) is not int or not 2 <= interval_seconds <= 60:
        raise FeedError("interval must be 2–60 seconds")
    if (count - 1) * interval_seconds > MAX_NOMINAL_SECONDS:
        raise FeedError("nominal waiting time must not exceed 900 seconds")
    if type(limit) is not int or not 1 <= limit <= 50:
        raise FeedError("order-book limit must be 1–50")
    return symbol


def validate_paper(strategy, config):
    if strategy not in STRATEGIES:
        raise SimulationError("unknown paper strategy")
    if set(config) != {"initial_cash", "fee_bps", "quantity_step", "max_execution_gap_ms"}:
        raise SimulationError("incomplete paper configuration")
    decimal_parameter(config["initial_cash"], minimum=Decimal("0.00000001"),
                      maximum=Decimal("1e12"), label="initial cash")
    decimal_parameter(config["fee_bps"], minimum=ZERO, maximum=Decimal("10000"),
                      label="fee bps")
    decimal_parameter(config["quantity_step"], minimum=Decimal("1e-20"),
                      maximum=Decimal("1e12"), label="quantity step")
    gap = config["max_execution_gap_ms"]
    if type(gap) is not int or gap <= 0:
        raise SimulationError("maximum execution gap must be positive")


def run_session(*, db, symbol="BTC-GBP", count=12, interval_seconds=10, limit=5,
                strategy=None, paper_config=None, on_observation=None,
                fetch=fetch_order_book, record=record_snapshot, sleep=time.sleep):
    """Fetch at most count times, sequentially and fail closed on any error.

    Paper mode replays only this session's unique observations after each new
    observation, using a fresh deterministic policy. No background worker,
    credential access or order execution exists. Cached DB history is not
    treated as new observations.
    """
    symbol = validate_collection(symbol, count, interval_seconds, limit)
    if strategy is not None:
        if count < 2 or paper_config is None:
            raise SimulationError("paper mode requires at least two requested observations and explicit assumptions")
        validate_paper(strategy, paper_config)
        paper_config = dict(paper_config)
    elif paper_config is not None:
        raise SimulationError("paper configuration requires a strategy")

    books = []
    attempted = inserted = duplicates = 0
    paper = None
    status, error = "completed", None

    try:
        for i in range(count):
            if i:
                # Sleep after the previous request and processing. Never catch
                # up or burst requests; no automatic retry (including HTTP 429).
                sleep(interval_seconds)
            attempted += 1
            book = fetch(symbol, limit)
            if book.symbol != symbol or book.region != "UK":
                raise FeedError("snapshot market or region mismatch")
            if books and book.timestamp_ms < books[-1].timestamp_ms:
                raise FeedError("exchange timestamp moved backwards")
            is_duplicate = bool(books and book.timestamp_ms == books[-1].timestamp_ms)
            if is_duplicate and book != books[-1]:
                raise FeedError("conflicting observation at repeated timestamp")

            if record(db, book):
                inserted += 1
            if is_duplicate:
                duplicates += 1
            else:
                books.append(book)
                if strategy is not None and len(books) >= 2:
                    paper = simulate(books, make_policy(strategy), **paper_config)
            if on_observation is not None:
                on_observation(book, len(books), is_duplicate, paper)
    except (FeedError, StoreError, SimulationError) as exc:
        status, error = "aborted", str(exc)
    except KeyboardInterrupt:
        status, error = "interrupted", "stopped by user"

    return SessionReport("paper" if strategy is not None else "collect", symbol,
                         status, error, count, attempted, len(books), inserted,
                         duplicates, interval_seconds, paper, strategy, paper_config)
