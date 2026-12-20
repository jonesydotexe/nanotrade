# NanoTrade v1.2 candidate acceptance

## Production baseline

PR #13 merged at f6c30ebd37d00940072643d2fd0e2dd5938e468c; post-merge push
CI 50573094079 passed, including Chromium and the scanner fixture validator.
The owner explicitly waived the v1.0 tag requirement; no other gate waived.
The PR #13 dev live capture 50571039867 at 1cbf44f90324abc3c0d6b80967ad11a9af5b4271
contained 64 distinct GBP markets, 64 valid quotes and three sampled books.
Its ZIP SHA256 matched GitHub and all 64 virtual costs were independently
cross-checked. The exact original rejected identifier remains unknown.

On 20 December 2026 the production root initially served an old bundle while
the deployment was progressing, then after refresh the canonical
/nanotrade/ loaded e252752c5c389247eabf. /nanotrade/docs/ served the same
bundle's CSS; reciprocal navigation and scanner sample rendered. The
post-merge main public capture remains to be rerun; the dev result is not
misrepresented as a fresh main capture.

## Scope

Bounded foreground sessions reuse the existing public configuration and
ticker GETs, without depth, authentication, scheduling, order paths,
account data or browser polling. The dashboard reads the export locally,
contains no new persistence, and uses existing CSP and immutable bundles.
Max 12 rounds/24 GETs, 5–60 seconds after completed rounds, <=2 MB,
<=500 distinct markets. Manual workflow uses three rounds, 10-second
interval, pinned existing tooling and contents:read. Stale data, gaps,
missing market rows and sparse sampling must remain visibly identified.

Python and JavaScript validate the same array-only recording and compute
midpoint spread in integer hundredths of a basis point, round the median
upwards, and use nearest-rank p90. No backfill, trading signal, profitability
claim or estimate of execution. Exact data source cannot be authenticated
from an imported file. See T17–T18 in THREAT_MODEL.md.

## Required gates

- [x] Local Python/JS regression tests, synthetic cross-language fixture.
- [ ] Fresh dev push and PR CI including desktop/mobile browser acceptance
  and fixture export validation.
- [ ] Owner-triggered existing public scanner workflow on dev; dev-only sequential monitor acceptance step adds a three-round capture after a 2-second pause (11 GETs total). Validate exact ZIP digest,
  content and CLI/dashboard results independently; stop if capture fails.
- [ ] Owner review/merge through existing branch protections.
- [ ] Post-merge CI, canonical Pages routes, public monitoring capture on main
  and local import. Keep prior asset bundles and no auto-release or account
  integration.

This is a research product, not a financial execution system. No security or
permission change was authorized. A green synthetic test does not establish
a successful live monitor. Formal release publication is separate. The dedicated manual monitor workflow cannot be dispatched until it is registered on the default branch (https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow). The existing scanner dispatch on dev is the pre-merge test route; normal scanner dispatch on main is unchanged.
