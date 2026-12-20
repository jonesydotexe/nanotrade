# nanotrade

Modular cryptocurrency market research, backtesting and paper-trading engine.

## v0.1 candidate

Public UK Revolut X order-book snapshots. Python 3.11+; no external Python
dependencies. Start in the repository root:

```sh
python -m nanotrade --help
python -m nanotrade orderbook --symbol BTC-GBP
python -m nanotrade orderbook --symbol BTC-GBP --json
python -m unittest discover -s tests -v
```

The snapshot command makes one unauthenticated GET to the
[documented public order-book endpoint](https://developer.revolut.com/docs/api/revolut-x-crypto-exchange),
using the UK region. Respect the exchange's rate limits (one request per
second for this endpoint); do not run repeated requests in a tight loop.
Prices use decimal arithmetic. The parser rejects stale timestamps, region
mismatches, malformed data and crossed/locked books.

A snapshot is not a guaranteed execution price. Validation cannot establish
the accuracy of external market data or detect every market-data anomaly.

## Boundaries

- No API keys, balance access, wallet access, orders, trading permissions or
  account data.
- No automated execution or financial recommendations.
- Tests use synthetic fixtures and mock network calls; they do not trade.
- Do not store personal balances or credentials in this repository.

## Roadmap

1. Public snapshots and CLI (this milestone).
2. Timestamped historical storage and data-quality checks.
3. Deterministic paper-trading/backtest engine, with conservative fills and
   explicit costs.
4. Compare strategies with cash and buy-and-hold benchmarks.
5. Research dashboard and virtual execution journal.

No strategy has demonstrated a positive edge.
