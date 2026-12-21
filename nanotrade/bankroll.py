"""Offline GBP paper pairs. Run python -m nanotrade.bankroll --help.

One synthetic instrument. Prices are pence per lot, quantities whole lots.
Each leg expires at the end of its own replay window. Supply the second
book after expiry of the first leg. No live quotes, API or real orders.
"""
import argparse
from dataclasses import dataclass

from .maker import Result, _integer, _side, replay


@dataclass(frozen=True)
class Rules:
    fee_bps: int = 0
    min_lots: int = 1
    min_pence: int = 1

    def __post_init__(self):
        _integer(self.fee_bps, 0)
        if self.fee_bps > 10000:
            raise ValueError("fee exceeds 100%")
        _integer(self.min_lots)
        _integer(self.min_pence)

    def fee(self, gross):
        # Round up once per executed order, including partial executions.
        return (gross * self.fee_bps + 9999) // 10000


@dataclass(frozen=True)
class Window:
    bid: int
    ask: int
    trades: tuple
    ahead: int = 0


@dataclass(frozen=True)
class Account:
    cash: int = 2500
    lots: int = 0
    cost: int = 0
    realised: int = 0
    fees: int = 0

    def __post_init__(self):
        for value in (self.cash, self.lots, self.cost, self.fees):
            _integer(value, 0)
        if type(self.realised) is not int or bool(self.lots) != bool(self.cost):
            raise ValueError("invalid ledger")


@dataclass(frozen=True)
class Receipt:
    account: Account
    result: Result


def order(account, rules, side, price, size, window):
    """Reject unfunded orders before matching. No leverage or shorts."""
    _side(side)
    _integer(price)
    _integer(size)
    gross = price * size
    if size < rules.min_lots or gross < rules.min_pence:
        return Receipt(account, Result("below-minimum", 0, size, 0, ()))
    if side == "buy" and gross + rules.fee(gross) > account.cash:
        return Receipt(account, Result("insufficient-cash", 0, size, 0, ()))
    if side == "sell" and size > account.lots:
        return Receipt(account, Result("insufficient-lots", 0, size, 0, ()))
    result = replay(side=side, limit=price, size=size, bid=window.bid,
                    ask=window.ask, ahead=window.ahead, trades=window.trades)
    qty = result.filled
    if not qty:
        return Receipt(account, result)
    value = price * qty
    fee = rules.fee(value)
    if side == "buy":
        updated = Account(account.cash - value - fee, account.lots + qty,
                          account.cost + value + fee, account.realised,
                          account.fees + fee)
    else:
        # Pooled average cost. Fractional pennies stay with unsold lots.
        basis = account.cost * qty // account.lots
        net = value - fee
        updated = Account(account.cash + net, account.lots - qty,
                          account.cost - basis, account.realised + net - basis,
                          account.fees + fee)
    return Receipt(updated, result)


def pair(account, rules, *, size, buy, sell, entry, exit_window):
    """Return entry and optional exit receipts. Never sell unfilled size."""
    _integer(sell)
    if entry.trades and exit_window.trades and entry.trades[-1][0] >= exit_window.trades[0][0]:
        raise ValueError("exit events must follow the entry window")
    first = order(account, rules, "buy", buy, size, entry)
    if not first.result.filled:
        return first, None
    return first, order(first.account, rules, "sell", sell,
                        first.result.filled, exit_window)


def gbp(pence):
    return f"{'-' if pence < 0 else ''}£{abs(pence)//100}.{abs(pence)%100:02d}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name, default in (("cash-pence", 2500), ("size", 10), ("buy", 100),
                          ("sell", 105), ("fee-bps", 0), ("min-lots", 1),
                          ("min-pence", 1), ("buy-volume", 10), ("sell-volume", 10)):
        parser.add_argument("--" + name, type=int, default=default,
                            help=f"synthetic {name} (default {default})")
    args = parser.parse_args()
    try:
        account = Account(args.cash_pence)
        rules = Rules(args.fee_bps, args.min_lots, args.min_pence)
        _integer(args.buy_volume, 0)
        _integer(args.sell_volume, 0)
        _integer(args.sell, 2)
        entry = Window(args.buy, args.buy + 1,
                       ((1, "sell", args.buy, args.buy_volume),) if args.buy_volume else ())
        exit_window = Window(args.sell - 1, args.sell,
                             ((2, "buy", args.sell, args.sell_volume),) if args.sell_volume else ())
        receipts = pair(account, rules, size=args.size, buy=args.buy, sell=args.sell,
                        entry=entry, exit_window=exit_window)
    except ValueError as exc:
        parser.error(str(exc))
    print("Synthetic paper replay | opening cash", gbp(account.cash))
    for side, receipt in zip(("Buy", "Sell"), receipts):
        if receipt is None:
            print(side, "skipped")
            continue
        a = receipt.account
        print(side, receipt.result.status, "| filled", receipt.result.filled,
              "| cash", gbp(a.cash), "| lots", a.lots, "| open cost", gbp(a.cost),
              "| fees", gbp(a.fees), "| realised P&L", gbp(a.realised))


if __name__ == "__main__":
    main()
