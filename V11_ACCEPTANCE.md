# v1.1 candidate acceptance and threat assessment

Base: v1.0 code merged as PR #11 at cfca247a95ce27c90ce25e71fa499a015fb62225.
Post-merge CI run 50567985502 succeeded. In the live browser the singular
project root resolved to the research app; dark theme, five strategy comparison
rows and immutable v0.9.1 UI bundle appeared. Main remained protected (required
PR/check, no bypass, force-push/deletion restricted); bot collaborator permission
write. Release publication was reported by the owner, but the Releases page
and v1.0.0 tag were not independently verified (no release listed when checked).
Do not claim a confirmed published tag.

## Scope and trust boundary

- Fixed public UK pair and ticker GET endpoints plus optional, capped order-book
  GETs. No credentials, account balances, transfers, private API, spot order
  execution, leverage, perpetuals, or wallet capability.
- Manual local CLI or manual GitHub workflow produces a public-only recording.
  The workflow has read-only contents permission and pinned official actions.
  No user bankroll is sent to it; no private journal or database artifact.
- Browser imports array-only JSON in memory with strict bounds, no objects, and
  unique market identifiers. CSP continues to deny all script network requests.
- Exact fixed-point affordability math (18-place integer model); base and quote
  minima, base increments, rounded-up quote cost/assumed fees. Recorded best
  ask is not executable eligibility. Depth and volume are historical
  characteristics, not a profitability or liquidity guarantee.
- Synthetic interactive tutorial; no persistent progress or financial advice.
- Dashboard lives at /nanotrade/, documentation at /nanotrade/docs/ with
  reciprocal relative links. No rename, domain purchase or settings changes.
  Old cached assets are retained. No new runtime dependencies or browser origin.

## New risks and mitigations

See T12–T16 in THREAT_MODEL.md. Reject malformed data, stale collection, region
mismatch, invalid precision, duplicate markets, crossed quotes, impossible
constraints and future capture time. Missing quotes have no eligibility result;
unsupported depth is visibly not sampled. Browser receives historical import
with time, no authenticated provenance. Rate limit: at most 7 requests per run,
1.1 seconds spacing and no automatic retries. Multiple user-started processes
can exceed provider limits; run only one collector at a time.

Revolut X API contract:
https://developer.revolut.com/docs/api/revolut-x-crypto-exchange
(configuration/pairs, tickers, order-book v2, public endpoints and rate limits).
This is an engineering assessment, not independent penetration testing.

## Acceptance checklist

- [x] Python scanner mock tests: fixed GET paths/no credential headers; bounded
  calls, active GBP join, strict JSON, missing quotes, region and timestamp,
  duplicate/crossed quote and rate-limit rejection.
- [x] Node tests: exact fee rounding and budget boundary, both minima, missing
  quotes, incompatible increments/max, strict array import and timestamp/size
  checks. Old replay/journal tests retained.
- [ ] Fresh dev push and pull request CI, including actual desktop/mobile
  dashboard/docs, scanner/import/filter, tutorial quiz, replay/journal and CSP.
- [ ] Owner review and merge through protect-main after v1.0 publication is
  reconciled or owner explicitly waives the formal release-tag gate.
- [ ] Verify post-merge CI, deployed root and docs, theme, tutorial, real public
  manual scan workflow and import exact artifact; validate the observed exchange
  response shape and actual GBP pair discovery. No private data or orders.
- [ ] Recheck protections and bot permissions, review residual risks; no release
  publication or further integration without separate owner authorization.

Stop after failing CI, malformed external data or unexpected privilege/network
change. Revert via reviewed PR if needed. No live financial execution is allowed.
