# nanotrade

Modular cryptocurrency market research, backtesting and paper-trading engine.

## v0.2 — local market history

Public UK Revolut X order-book snapshots and append-only local SQLite history. Python 3.11+; no external Python
dependencies. Start in the repository root:

```sh
python -m nanotrade --help
python -m nanotrade orderbook --symbol BTC-GBP
python -m nanotrade orderbook --symbol BTC-GBP --json
python -m nanotrade record --symbol BTC-GBP
python -m nanotrade history --symbol BTC-GBP --limit 20
python -m nanotrade history --json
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

## Local history

The `record` command retrieves exactly one snapshot and stores it, including
all returned bid/ask levels, in `data/market.sqlite3` by default. Use
`--db PATH` on both commands to choose a different local file. Identical
snapshots (same market, region, exchange timestamp and book) are idempotent;
conflicting snapshots at the same timestamp are rejected, never overwritten.
SQLite writes are transactional and use a versioned schema. Decimal prices
and quantities are preserved as strings. The `history` command reads local
observations in descending exchange timestamp order and never calls the API.

This is a snapshot journal, not a historical backfill, complete tick feed or
OHLCV candle archive. It contains only observations you recorded yourself.
No automatic scheduler or trading system has been added. The default data
directory is ignored by Git; don't commit private local databases.

## Boundaries

- No API keys, balance access, wallet access, orders, trading permissions or
  account data.
- No automated execution or financial recommendations.
- Tests use synthetic fixtures and mock network calls; they do not trade.
- Do not store personal balances or credentials in this repository.

## Roadmap

1. Public snapshots and CLI (implemented).
2. Timestamped local snapshot storage and data-quality checks (this milestone).
3. Deterministic paper-trading/backtest engine, with conservative fills and
   explicit costs.
4. Compare strategies with cash and buy-and-hold benchmarks.
5. Research dashboard and virtual execution journal.

No strategy has demonstrated a positive edge.
