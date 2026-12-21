# v1.3.1 · £25 paper pairs

Run from the repository root with Python 3.11 or later.

```sh
python -m nanotrade.bankroll --size 10 --buy 100 --sell 105 --fee-bps 10 --min-lots 1 --min-pence 100
python -m nanotrade.bankroll --fee-bps 10 --sell-volume 4
python -m nanotrade.bankroll --buy-volume 0
```

Each command starts a new synthetic account with 2500 pence. Override this with
`--cash-pence`. Prices are whole pence per synthetic lot. The example book
places the bid at your buy price and later the ask at your sell price, with
a one-penny spread and zero queue ahead. Sell prices must be at least 2p
in this demo. Opposing volumes default to ten lots per leg. You control
these fills, so the results cannot establish profitability.

The first run spends £10.01 and receives £10.48 after fees. The second
leaves six lots costing £6.01 open and realises 19p. The third skips the exit.

For custom books use Account, Rules, Window and pair from nanotrade.bankroll.
Pass tuples of (sequence, aggressor side, price, lots) in chronological order
across both windows, and specify earlier lots at the limit with Window.ahead.
Use the last nonempty receipt's account for the next pair on the same market.
Use order to close leftover inventory. There is no persistence between processes.

Each window expires its unfilled remainder before the next order. The sell
requests exactly the filled buy quantity. Minimum lots and gross pence apply
at submission, so a small partial buy can leave inventory below the exit
minimum. Crossing orders, shorts and unaffordable buys cannot execute.

Defaults are illustrative, with zero fees and minimums of one lot and one
penny. Fees in basis points apply to each leg's aggregate executed value,
rounded up to a penny. Buys include fees in pooled cost. Sales deduct fees
from proceeds and allocate average cost rounded down to pennies, carrying
the residual cost until liquidation. Open lots have no unrealised gains
included in realised P&L. No exchange rules, credentials or API are used.
