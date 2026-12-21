"""Offline single-order FIFO experiment. Prices in ticks, sizes in lots."""
from dataclasses import dataclass


def _integer(value, minimum=1):
    if type(value) is not int or value < minimum:
        raise ValueError(f"expected integer >= {minimum}")


def _side(value):
    if value not in ("buy", "sell"):
        raise ValueError("expected buy or sell")


@dataclass(frozen=True)
class Result:
    status: str
    filled: int
    remaining: int
    ahead: int
    fills: tuple[tuple[int, int], ...]  # (event sequence, lots)


def replay(*, side, limit, size, bid, ask, ahead, trades):
    """Replay ordered (sequence, aggressor side, price, lots) after submission.

    Supply one market and an explicit estimate of earlier lots at the limit.
    Only exact-price opposing prints count. Ignore cancellations and through
    trades. No fees, latency, account checks, repricing or exchange connection.
    """
    _side(side)
    for value in (limit, size, bid, ask):
        _integer(value)
    _integer(ahead, 0)
    if bid >= ask:
        raise ValueError("invalid opening book")
    if (side == "buy" and limit >= ask) or (side == "sell" and limit <= bid):
        return Result("rejected", 0, size, 0, ())
    if ahead and bid < limit < ask:
        raise ValueError("inside-spread order cannot have displayed lots ahead")

    remaining = size
    fills = []
    previous = 0
    for seq, aggressor, price, lots in trades:
        _integer(seq, previous + 1)
        previous = seq
        _side(aggressor)
        _integer(price)
        _integer(lots)
        if not remaining or aggressor == side or price != limit:
            continue
        consumed = min(ahead, lots)
        ahead -= consumed
        taken = min(remaining, lots - consumed)
        if taken:
            remaining -= taken
            fills.append((seq, taken))
    status = "filled" if not remaining else "partial" if fills else "resting"
    return Result(status, size - remaining, remaining, ahead, tuple(fills))


if __name__ == "__main__":
    print("Synthetic buy, 5 lots at 100 ticks")
    for queue in (3, 6):
        print("Ahead", queue, replay(side="buy", limit=100, size=5, bid=100,
              ask=102, ahead=queue, trades=[(1, "sell", 100, 6)]))
