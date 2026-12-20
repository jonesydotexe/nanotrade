"""Fixed, illustrative spot policies for controlled offline comparisons."""
from collections import deque
from decimal import Decimal

from .backtest import BENCHMARKS, ONE, ZERO, Signal, SimulationError, simulate

STRATEGIES = ("cash", "buy-hold", "rebalance", "trend", "mean-reversion")
MIN_COMPARISON_OBSERVATIONS = 13


def midpoint(book):
    return book.midpoint


def target_exposure(book, portfolio, target, tolerance=ZERO):
    """Approximate a target using the current midpoint, not a future quote."""
    value = portfolio.units * midpoint(book)
    total = value + portfolio.cash
    if total <= ZERO:
        return Signal()
    exposure = value / total
    if abs(exposure - target) <= tolerance:
        return Signal()
    difference = total * target - value
    if difference > ZERO and portfolio.cash > ZERO:
        return Signal("buy", min(ONE, difference / portfolio.cash))
    if difference < ZERO and value > ZERO:
        return Signal("sell", min(ONE, -difference / value))
    return Signal()


def _rebalance(index, book, portfolio):
    return target_exposure(book, portfolio, Decimal("0.5"), Decimal("0.05"))


def make_policy(name):
    """Return a fresh policy instance; rolling windows never share run state."""
    if name in BENCHMARKS:
        return BENCHMARKS[name]
    if name == "rebalance":
        return _rebalance
    if name == "trend":
        window = deque(maxlen=12)

        def trend(index, book, portfolio):
            window.append(midpoint(book))
            if len(window) < 12:
                return Signal()
            values = tuple(window)
            fast = sum(values[-5:], ZERO) / 5
            slow = sum(values, ZERO) / 12
            return target_exposure(book, portfolio, ONE if fast > slow else ZERO,
                                   Decimal("0.05"))
        return trend
    if name == "mean-reversion":
        window = deque(maxlen=10)

        def mean_reversion(index, book, portfolio):
            value = midpoint(book)
            if len(window) < 10:
                window.append(value)
                return Signal()
            # Reference excludes the current observation.
            reference = sum(window, ZERO) / 10
            window.append(value)
            change = (value - reference) / reference
            if change <= Decimal("-0.01"):
                return target_exposure(book, portfolio, Decimal("0.5"), Decimal("0.05"))
            if change >= Decimal("0.01"):
                return target_exposure(book, portfolio, ZERO, Decimal("0.05"))
            return Signal()
        return mean_reversion
    raise SimulationError("unknown strategy")


def compare(books, **config):
    """Use identical observations and assumptions for every fixed policy."""
    observations = tuple(books)
    if len(observations) < MIN_COMPARISON_OBSERVATIONS:
        raise SimulationError("comparison requires at least 13 observations "
                              "(trend warm-up and next-observation execution)")
    return {name: simulate(observations, make_policy(name), **config)
            for name in STRATEGIES}
