"""Summaries of recorded observation coverage, not market completeness."""
from decimal import Decimal
from statistics import median

from .backtest import SimulationError


def summarize_quality(books, *, max_gap_seconds):
    books = tuple(books)
    if not books:
        raise SimulationError("no recorded observations")
    if type(max_gap_seconds) is not int or max_gap_seconds <= 0:
        raise SimulationError("maximum gap must be positive")
    symbol, region = books[0].symbol, books[0].region
    if any((book.symbol, book.region) != (symbol, region) for book in books):
        raise SimulationError("mixed markets in quality report")
    gaps = [b.timestamp_ms-a.timestamp_ms for a,b in zip(books,books[1:])]
    if any(gap <= 0 for gap in gaps):
        raise SimulationError("observations are not strictly chronological")
    spreads = [book.spread_bps for book in books]
    return {
        "symbol": symbol, "region": region,
        "observations": len(books),
        "first_timestamp_ms": books[0].timestamp_ms,
        "last_timestamp_ms": books[-1].timestamp_ms,
        "span_seconds": Decimal(books[-1].timestamp_ms-books[0].timestamp_ms)/1000,
        "median_gap_seconds": median([Decimal(gap)/1000 for gap in gaps]) if gaps else None,
        "max_gap_seconds": Decimal(max(gaps))/1000 if gaps else None,
        "gaps_over_threshold": sum(gap > max_gap_seconds*1000 for gap in gaps),
        "gap_threshold_seconds": max_gap_seconds,
        "median_spread_bps": median(spreads),
        "max_spread_bps": max(spreads),
    }
