# nanotrade

Modular cryptocurrency market research, backtesting and paper-trading engine.

## v1.2.0 candidate — bounded market monitoring and historical spread analysis

[Dashboard](https://jonesydotexe.github.io/nanotrade/) ·
[Documentation](https://jonesydotexe.github.io/nanotrade/docs/)

v1.0 was merged and its public research dashboard was verified. In this
candidate the root is the dashboard itself, and /docs/ is a dedicated
documentation page with reciprocal navigation. The repository stays singular
(nanotrade); no rename or Pages settings change. Previously cached full bundles
are retained. v1.1.1 is deployed; the v1.2 candidate requires review and live acceptance.

Public UK Revolut X order-book snapshots and append-only local SQLite history. Python 3.11+; no external Python
dependencies. Start in the repository root:

```sh
python -m nanotrade --help
python -m nanotrade orderbook --symbol BTC-GBP
python -m nanotrade orderbook --symbol BTC-GBP --json
python -m nanotrade record --symbol BTC-GBP
python -m nanotrade history --symbol BTC-GBP --limit 20
python -m nanotrade history --json
python -m nanotrade backtest --strategy buy-hold --cash 100 --fee-bps 10
python -m nanotrade compare --cash 100 --fee-bps 10
python -m nanotrade evaluate --cash 100 --fee-bps 10 --split-percent 70
python -m nanotrade collect --count 13 --interval 10
python -m nanotrade paper --strategy cash --cash 100 --fee-bps 10 --count 13 --interval 10 --journal data/paper-session.json
python -m nanotrade quality --max-gap-seconds 300
python -m nanotrade journal data/paper-session.json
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
Collection can run as a bounded foreground session; there is no background scheduler or live trading system. The default data
directory is ignored by Git; don't commit private local databases.

## Offline benchmark simulation

Record at least two chronological observations first. The `backtest` command
reads the latest local snapshots without network access, then replays them
oldest to newest. `--benchmark cash` holds virtual cash; `--benchmark buy-hold`
issues a one-time virtual buy signal at the first observation. These are
benchmarks, not recommendations. The default virtual
starting balance is 100 units of quote currency. A fee assumption in basis
points is required; the example 10 bps is illustrative, not verified fees.

Signals may buy with a fraction of available virtual cash or sell a fraction
of held virtual units. Each signal is evaluated for execution against displayed
depth at the **next** recorded observation, using asks for buys and bids for
sells. Unfilled depth is not extrapolated, and intent expires when the next
observation is farther away than `--max-gap-seconds` (default 300). A virtual
quantity increment defaults to 0.00000001; this is not a verified exchange
instrument constraint. Fees reduce balances without forced currency rounding.
No borrowing, leverage or short selling is possible.

The model assumes accessible displayed liquidity, does not reproduce queue
position, intra-snapshot events, market impact, actual slippage or exchange
minimum orders, and does not force a final liquidation. Equity is virtual
cash plus held units marked at recorded best bid; this is not executable
liquidation value. Results include fees, return, drawdown and fill details
(`--json`). Sparse or inconsistent sampling can make results misleading.
No simulated result demonstrates a profitable edge.

## Controlled strategy comparisons

The `compare` command runs the same data, virtual starting balance, quantity
step, fee assumptions and expiry gap for five fixed policies, in the following
order (not ranked):

- Cash: no crypto exposure.
- Buy and hold: one virtual buy signal at the first observation.
- Rebalance: target 50% midpoint-marked crypto exposure with a five
  percentage-point tolerance.
- Trend: after a 12-observation warm-up, compare trailing 5/12-observation
  midpoints, targeting 100% exposure when the shorter mean exceeds the
  longer mean, otherwise 0%, with a five percentage-point tolerance.
- Mean reversion: compare the current midpoint with the previous 10-observation
  average; at or below −1%, target 50%, at or above +1%, target 0%, using the
  same tolerance. Between thresholds, hold.

These fixed illustrative rules use observation counts, not time intervals.
The warm-up requires at least 13 observations for a full comparison, which is
only a technical minimum and far too little to infer a reliable edge. Results
are not risk-adjusted and should not be interpreted as rankings or forecasts;
a systematic evaluation would require independent test samples across market
conditions and realistic execution costs. Limit-order/grid tests are deferred
until queue/fill assumptions can be modelled without claiming unwarranted fills.

## Bounded foreground collection and paper sessions

`collect` requests a finite number of public snapshots; `paper` uses the same
collector and replays only its new session observations with virtual balances.
It prints progress after each observation and optionally writes a new local JSON
journal (never overwrites an existing file). The `--json` flag writes a final
summary to stdout; progress goes to stderr. Keyboard interrupt ends the
session and preserves recorded snapshots and the available virtual result.

The interval is 2–60 seconds of waiting **after** each previous request and its
processing, with at most 120 GET attempts and at most 900 seconds nominal wait
time (network time is additional). No bursts, retries or background processes.
Any failed request, rate limit, market mismatch, storage failure, or conflicting
or backward exchange timestamp stops the session. Identical repeated timestamps
do not advance the virtual timeline. An interrupted or aborted session cannot
be treated as a completed backtest. All quote assumptions are simulated.

Default paper strategy is cash only; fees must be explicitly assumed.
The optional journal contains virtual data, not account statements. Keep it
inside the ignored `data/` folder or outside the repository.

## Mobile-friendly real-data capture

On GitHub, go to **Actions → Capture public market snapshots → Run workflow**.
The optional manually triggered workflow lets you choose 13 or 48 public
BTC/GBP order-book GET requests spaced by at least 5 seconds. It uses no account credentials
or secret, has read-only repository access, and uploads only public market
history JSON if the requested number of unique observations were successfully captured. Unzip
the `nanotrade-public-history` artifact and import `history.json` into the
Pages demo. The artifact expires after three days. Nothing runs on a schedule.
The live endpoint and availability from the runner must be verified by an
actual manual run; CI tests do not call the exchange.

## Descriptive performance and chronological holdout

`evaluate` splits the recorded sequence chronologically (default 70% early
development / 30% later holdout). Each of the five fixed policies starts each
disjoint segment with fresh virtual cash, a fresh policy state and the same
execution assumptions. No parameters are fitted, selected or optimized by
this command. At least 13 observations per segment are required (technical
warm-up only; 48 observations suffice for the default split). There is no
cross-segment fill or warm-up transfer. Looking at a holdout and then changing
rules compromises its independence; this demonstration is not an independent
test of an edge.

Reported metrics include excess total return vs cash and buy-and-hold in
percentage points, empirical mean observation-to-observation equity returns,
sample volatility of defined observation returns (not annualized), and
mean realized virtual sell-event P&L inclusive of assumed fees. Sell-event
P&L uses average acquisition cost; it is not a closed-position expectancy.
If no sell occurred, that mean and win fraction are unavailable. Intervals
with zero starting equity are reported as undefined, rather than silently
divided by zero. Nonuniform sampling, sparse data, limited depth and unrealistic
cost assumptions invalidate broad conclusions. No metric forecasts future
returns. The browser offers the same descriptive holdout in approximate arithmetic.

## Dashboard and journal review

The offline `quality` command reports recorded span, observation count, median
and maximum time gap, gaps exceeding a configurable threshold, and observed
median/maximum spread in basis points. These describe recorded observations,
not continuous market coverage or guaranteed executable liquidity.

The `journal PATH` command inspects a local paper-session JSON file, including
simulation status, virtual returns/drawdown/costs, and observation counts.
Its versioned format accepts legacy v0.5 unversioned reports. The Python
validator checks internal shape, chronology, portfolio totals, drawdown,
and fee arithmetic; it cannot authenticate a source or reconstruct actual
execution without the original data. Partial journals are distinguished
from completed sessions.

Pages has separate **Market replay** and **Paper journal** views, with a clearly
labelled synthetic example and optional file import. The browser validates
imported reports approximately, using floating-point arithmetic, and displays
virtual equity, fills, assumptions and incomplete-session warnings. Imported
files are not sent anywhere or persisted by the page. Python remains canonical.

## Browser demo (GitHub Pages)

Static, mobile-friendly dashboard at the project root, with System, Light and Dark theme selection (session-only; System follows your device), with a five-policy comparison, clearly labelled synthetic
sample and optional import of local `history --json` output. The file is
read locally in your browser and not uploaded. No network market requests or
authentication from the demo. The browser model uses approximate floating
point arithmetic; the Python CLI uses Decimal and remains canonical.

The dashboard and documentation reference a content-addressed asset bundle. Edit the canonical source files in `ui/`, then run `python tools/bundle_ui.py --write` and commit the new bundle plus both index files (CI verifies them). Previous bundles and legacy unversioned files under docs/ are retained byte-for-byte; cached pages may still reference them. There is no runtime build or new network dependency.

Run locally from the repository root with
`python -m http.server 8000`, then visit
`http://localhost:8000/` for the dashboard or `http://localhost:8000/docs/`
for documentation. GitHub Pages should serve `main` / `(root)` after merge;
no change to the existing root-based deployment is required.

## Boundaries

- No API keys, balance access, wallet access, orders, trading permissions or
  account data.
- No automated execution or financial recommendations.
- Tests use synthetic fixtures and mock network calls; they do not trade.
- Do not store personal balances or credentials in this repository.

## Nanostakes market scanner (v1.1 candidate)

The scanner starts with explicitly synthetic examples. It accepts only an
array-only JSON recording from the public UK configuration/ticker collector:

```sh
python -m nanotrade scan --depth-books 3 > scan.json
```

Or use the manual [public scan workflow](https://github.com/jonesydotexe/nanotrade/actions/workflows/scan-public.yml)
after the owner merges it. This requests UK pair settings and tickers once each,
then up to five order books in alphabetical order with at least 1.1 seconds
between completed requests. Any failed request or validation aborts the export;
there is no retry burst, scheduling or account access. Import the file through
the Market scanner view. The capture workflow runs the exact dashboard import
parser and virtual cost calculation before uploading an artifact. The array schema is
`["nanotrade-scan-v1","UK",captured_ms,ticker_ms,rows]`. Each row contains
`[symbol,base_step,quote_step,min_base,max_base,min_quote,bid,ask,quote_volume_24h,depth]`,
where a missing quote is three nulls and depth is null or
`[book_timestamp_ms,bid_top5_quote_notional,ask_top5_quote_notional]`.
Decimal fields are strings; import is limited by type, timestamps, row count,
precision, byte count and nesting, rejects duplicate symbols and all objects.

The browser estimates a minimum base increment multiple satisfying both
minima and the recorded best ask, rounding quote cost and assumed fee up to
the configured quote increment with exact integer arithmetic. This is a
conservative *model*, not exchange validation: book quantity at the best ask,
future pricing, partial fills, account-specific constraints and fee rounding
are not verified. Depth is a top-five recorded aggregate for selected pairs,
not an estimate of executable quantity. No quote or incompatible constraints
means no affordability result. Even a within-budget estimate is not a trade
recommendation. The import's capture time is always visible and its
provenance cannot be independently established.

Six tutorial lessons cover the virtual bankroll, bid/ask spread, minimum
constraints, data quality, strategy comparison and virtual journal. Answers,
filters, bankroll and theme are in browser memory only.

## Market monitor (v1.2 candidate)

Record a manually started foreground session of 2–12 public GBP scanner rounds
with 5–60 seconds after each completed round:

```sh
python -m nanotrade monitor --count 3 --interval 10 > monitor.json
python -m nanotrade spreads monitor.json
```

Or run the manual [public monitoring workflow](https://github.com/jonesydotexe/nanotrade/actions/workflows/monitor-public.yml)
on main after merge. For pre-merge acceptance, manually dispatch the existing
[public scan workflow](https://github.com/jonesydotexe/nanotrade/actions/workflows/scan-public.yml) on dev. It records the normal scanner artifact and then, after at least two seconds, a separate three-round monitor artifact (11 fixed GETs total). This avoids dispatching a new workflow before its file exists on the default branch. The dedicated monitoring workflow
captures three rounds, validates the exact exported file with the browser
parser and Python CLI, and retains the public artifact for three days. A scan
uses two fixed public GETs (catalogue then tickers); no depth samples, retries,
background polling, schedule, keys or account access. Max 24 GETs per local
session, at least 1.1 s within a scan and at least 5 s after each round. Do not
run simultaneous sessions against the same provider rate limit.

The array-only monitor export is
`["nanotrade-monitor-v1","UK",[scan1,scan2,...]]`. It embeds the existing
scan schema, without depth. Reject duplicate/out-of-order captured or ticker
timestamps, inconsistent UK records, missing/invalid constraints, crossed
quotes, overlong/deep inputs, >500 distinct markets, and >2 MB. No partial
file is emitted on a failed session; shell redirection may leave an empty
file which import rejects. Nothing is committed or uploaded except the
public workflow artifact. Import the JSON into **Market monitor** locally.

Per-market: quoted observations / rounds, newest-round spread, median,
nearest-rank 90th percentile, min/max, max interval between valid observed
quotes, and the actual chronological observations (missing values remain
missing). Spread is symmetric midpoint basis points rounded upward to
0.01 bps, with an upward-rounded median; Python Decimal and browser BigInt
implement the same arithmetic. These measurements represent only sparse
observations in the recording, not continuous market coverage, future
availability, execution estimates, or evidence of profitability. The dashboard
includes a clearly fabricated example; no app data persists or leaves the page.
See [v1.2 acceptance](V12_ACCEPTANCE.md).

## Roadmap

1. Public snapshots and CLI (implemented).
2. Timestamped local snapshot storage and data-quality checks (implemented).
3. Deterministic offline snapshot simulator with explicit costs (implemented).
4. Compare fixed illustrative policies with cash and buy-and-hold benchmarks (implemented).
5. Bounded public data collection and foreground virtual sessions (implemented).
6. Research dashboard and virtual journal review (implemented).
7. Descriptive statistics and chronological holdout (implemented).
8. Reliability hardening and documented [threat model](THREAT_MODEL.md) (this milestone).
9. MVP acceptance, live public-capture verification, theme selection and toolchain refresh (v0.9).
   - v0.9.1: fix mixed cached CSS/JS in Pages with a content-addressed complete UI bundle; deploy and verify before v1.0.
10. v1.0 educational research MVP (merged; live deployment verified; owner explicitly waived formal v1.0 tag requirement on 20 December 2026).
11. v1.1 nanostakes market scanner and interactive tutorial (merged, v1.1.1 live dev data and production dashboard verified): UK GBP pair configuration, minimum-size and step validation, spread and displayed depth comparisons, simulated budget/cost filtering, six local lessons. Public GETs only; no exchange authentication or order execution. See [v1.1 acceptance](V11_ACCEPTANCE.md).
12. v1.2 bounded market monitoring and historical spread analysis (candidate).
13. Any external integration requires a separate review (proposed).

No strategy has demonstrated a positive edge.

## MVP release gates

See [THREAT_MODEL.md](THREAT_MODEL.md) for the risk register, trust boundaries,
security controls and required acceptance evidence. See [SECURITY.md](SECURITY.md)
for reporting guidance. The owner authorized preparation of the v1.0 release PR, not automatic merge, release publication or private integration. See [MVP_ACCEPTANCE.md](MVP_ACCEPTANCE.md) for observed evidence and the release/rollback checklist.

Before any new release or integration with another project or service:
- Reconcile and document the trust boundaries, threat model and abuse cases.
- Audit imported data validation, public API integrity, local data handling,
  GitHub Actions supply chain, access permissions and deployment.
- Verify a real public capture and end-to-end browser import. Do not infer a
  profitable strategy from the demonstration or a single holdout experiment.
- Keep authentication credentials and real-order execution outside the scope
  of the research MVP. Repeat the threat model when integrating any other
  service, and obtain separate approval before expanding security boundaries.
