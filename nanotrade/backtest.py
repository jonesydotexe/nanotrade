"""Deterministic, offline spot simulation against recorded book snapshots."""
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_DOWN, localcontext

from .feed import OrderBook, parse_order_book, FeedError

ZERO = Decimal(0)
ONE = Decimal(1)


class SimulationError(Exception):
    """The simulation configuration or input data is invalid."""


@dataclass(frozen=True)
class Signal:
    side: str = "hold"
    fraction: Decimal = ZERO


@dataclass(frozen=True)
class Portfolio:
    cash: Decimal
    units: Decimal = ZERO


@dataclass(frozen=True)
class Fill:
    timestamp_ms: int
    side: str
    quantity: Decimal
    gross_quote: Decimal
    fee_quote: Decimal
    # For buys, remaining fee-inclusive quote budget; for sells, remaining units.
    remaining: Decimal


@dataclass(frozen=True)
class Point:
    timestamp_ms: int
    cash: Decimal
    units: Decimal
    equity: Decimal


@dataclass(frozen=True)
class Result:
    symbol: str
    initial_cash: Decimal
    final_equity: Decimal
    return_pct: Decimal
    max_drawdown_pct: Decimal
    total_fees: Decimal
    final_cash: Decimal
    final_units: Decimal
    expired_signals: int
    unfilled_signals: int
    terminal_signal_unexecuted: bool
    fills: tuple[Fill, ...]
    points: tuple[Point, ...]


def decimal_parameter(value, *, minimum, maximum, label):
    try:
        if not isinstance(value, (str, Decimal, int)) or isinstance(value, bool):
            raise InvalidOperation
        if len(str(value)) > 256:
            raise InvalidOperation
        result = Decimal(value)
    except (InvalidOperation, ValueError) as exc:
        raise SimulationError(f"invalid {label}") from exc
    if not result.is_finite() or abs(result.as_tuple().exponent) > 1000 or not minimum <= result <= maximum:
        raise SimulationError(f"{label} outside simulation bounds")
    return result


def cash_benchmark(index, book, portfolio):
    return Signal()


def buy_hold_benchmark(index, book, portfolio):
    return Signal("buy", ONE) if index == 0 else Signal()


BENCHMARKS = {"cash": cash_benchmark, "buy-hold": buy_hold_benchmark}


def _check_signal(signal):
    if not isinstance(signal, Signal) or signal.side not in ("hold", "buy", "sell"):
        raise SimulationError("invalid strategy signal")
    fraction = decimal_parameter(signal.fraction, minimum=ZERO, maximum=ONE,
                                 label="signal fraction")
    if signal.side == "hold" and fraction != ZERO:
        raise SimulationError("hold signal must have zero fraction")
    if signal.side != "hold" and fraction <= ZERO:
        raise SimulationError("buy/sell signal must have a positive fraction")
    return Signal(signal.side, fraction)


def _check_book(book):
    if not isinstance(book, OrderBook):
        raise SimulationError("expected order-book snapshots")
    try:
        def levels(items):
            return [{"price": str(x.price), "quantity": str(x.quantity)} for x in items]
        parsed = parse_order_book({
            "data": {"bids": levels(book.bids), "asks": levels(book.asks)},
            "metadata": {"timestamp": book.timestamp_ms, "region": book.region},
        }, book.symbol, now_ms=book.timestamp_ms)
        if parsed != book:
            raise SimulationError("noncanonical snapshot")
    except (FeedError, TypeError, AttributeError) as exc:
        raise SimulationError("invalid input snapshot") from exc


def _floor_to_step(amount, step):
    return (amount / step).to_integral_value(rounding=ROUND_DOWN) * step


def _execute(book, portfolio, signal, fee_rate, step):
    # Each intent is simulated once at the *next* recorded book, never at the
    # quote used to generate the signal. There is no extrapolation beyond depth.
    buy = signal.side == "buy"
    levels = book.asks if buy else book.bids
    remaining = (portfolio.cash if buy else portfolio.units) * signal.fraction
    gross = fees = units = ZERO
    for level in levels:
        if remaining <= ZERO:
            break
        unit_cost = level.price * (ONE + fee_rate)
        capacity = remaining / unit_cost if buy else remaining
        quantity = _floor_to_step(min(level.quantity, capacity), step)
        if not quantity:
            continue
        value = quantity * level.price
        fee = value * fee_rate
        # Guard against a rounded division ever exceeding the budget.
        if buy and value + fee > remaining:
            quantity -= step
            if quantity <= ZERO:
                continue
            value = quantity * level.price
            fee = value * fee_rate
        remaining -= value + fee if buy else quantity
        gross += value
        fees += fee
        units += quantity
    if not units:
        return portfolio, None
    if buy:
        new = Portfolio(portfolio.cash - gross - fees, portfolio.units + units)
    else:
        new = Portfolio(portfolio.cash + gross - fees, portfolio.units - units)
    if new.cash < ZERO or new.units < ZERO:
        raise SimulationError("simulation attempted to exceed available assets")
    return new, Fill(book.timestamp_ms, signal.side, units, gross, fees, remaining)


def simulate(books, policy, *, initial_cash, fee_bps, quantity_step="0.00000001",
             max_execution_gap_ms=300_000):
    """Simulate one market; policy sees only the current observation and portfolio.

    Results mark held units at observed best bid, not at guaranteed liquidation
    value. Execution assumes displayed depth is accessible at the next observation.
    """
    with localcontext() as ctx:
        ctx.prec = 60
        initial_cash = decimal_parameter(initial_cash, minimum=Decimal("0.00000001"),
                                         maximum=Decimal("1e12"), label="initial cash")
        rate = decimal_parameter(fee_bps, minimum=ZERO, maximum=Decimal("10000"),
                                 label="fee bps") / 10000
        step = decimal_parameter(quantity_step, minimum=Decimal("1e-20"),
                                 maximum=Decimal("1e12"), label="quantity step")
        if type(max_execution_gap_ms) is not int or max_execution_gap_ms <= 0:
            raise SimulationError("maximum execution gap must be positive")
        if not callable(policy):
            raise SimulationError("a strategy policy is required")
        books = tuple(books)
        if len(books) < 2:
            raise SimulationError("at least two recorded snapshots are required")
        market = (books[0].symbol, books[0].region) if isinstance(books[0], OrderBook) else None
        previous = None
        for book in books:
            _check_book(book)
            if (book.symbol, book.region) != market:
                raise SimulationError("mixed markets or regions")
            if previous is not None and book.timestamp_ms <= previous:
                raise SimulationError("snapshots must be strictly chronological")
            previous = book.timestamp_ms

        portfolio = Portfolio(initial_cash)
        peak = initial_cash
        drawdown = ZERO
        fills = []
        points = []
        expired = unfilled = 0
        pending = Signal()
        previous = None
        for i, book in enumerate(books):
            if pending.side != "hold":
                if book.timestamp_ms - previous > max_execution_gap_ms:
                    expired += 1
                else:
                    portfolio, fill = _execute(book, portfolio, pending, rate, step)
                    if fill is None:
                        unfilled += 1
                    else:
                        fills.append(fill)
            equity = portfolio.cash + portfolio.units * book.bids[0].price
            peak = max(peak, equity)
            drawdown = max(drawdown, (peak - equity) / peak * 100)
            points.append(Point(book.timestamp_ms, portfolio.cash, portfolio.units, equity))
            pending = _check_signal(policy(i, book, portfolio))
            previous = book.timestamp_ms
        final = points[-1].equity
        return Result(market[0], initial_cash, final,
                      (final - initial_cash) / initial_cash * 100, drawdown,
                      sum((fill.fee_quote for fill in fills), ZERO),
                      portfolio.cash, portfolio.units, expired, unfilled,
                      pending.side != "hold", tuple(fills), tuple(points))
