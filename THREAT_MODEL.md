# NanoTrade v1.2 candidate — threat model and release gates

Status: engineering assessment for the public-data research MVP, 20 December
2026. Not an independent penetration test, certification, trading-system
approval or evidence of a profitable strategy. The maintainer must review this
assessment and its residual risks before releasing v1.0; the owner accepted
those documented risks and authorized release-PR preparation on 20 December
2026. Publication and merge remain separately controlled.

## Scope and invariants

- Public UK order-book snapshot, pair configuration and ticker GETs only; no authentication, account access,
  wallet, private data, order submission, perpetuals, leverage or borrowing.
- Local CLI and SQLite snapshot store; separately hosted static research page.
- Virtual spot portfolios and journal reports. The browser uses approximate
  arithmetic; Python Decimal is canonical. Neither is an execution venue.
- A human reviews and merges changes through the protected default branch.
  This work does not change branch rules, permissions, hosting or DNS.

## Data flow and trust boundaries

```
Public exchange <-- read-only HTTPS GET -- CLI (local user)
      |                                    |
 untrusted snapshots                     local SQLite (user-controlled)
      +----------------------------------> validated observations
                                           |
                                      offline simulation
                                           |
                          local history JSON / paper journal JSON
                                           |
                        user-selected file | (browser-memory-only)
                                           v
                 GitHub Pages static assets -> offline research view
                 (public source)                      |
                 no browser API access, credentials, uploads or orders

Human owner -> reviewed PR -> protected main -> GitHub Pages assets
Bot (write) -> dev -> CI runner (read-only repository token)
Manual capture -> public GETs -> public history artifact (3 days)
```

**Assets:** correctness and provenance of observations, simulation assumptions
and outputs; local journals; repository integrity, signing/identity and owner
authority, CI/build inputs, public page integrity and availability.

**Adversaries:** malformed or misleading market data; crafted JSON imports;
malicious dependency/action or contribution; compromised owner/bot/host;
accidental misuse and misleading interpretation of paper results.

**Assumptions:** OS, browser, Python, TLS trust store and GitHub are trusted
infrastructure. The user controls their local DB and import files; opening an
arbitrary attacker-supplied SQLite database is unsupported. No claims are made
about an already-compromised host or browser extension.

## Risk register (STRIDE-informed)

Impact and likelihood are qualitative judgments, not measured probabilities.
"Mitigated" means the listed control was implemented, not that the risk is gone.

| ID | Threat / impact | Existing and v0.8 controls | Residual / status |
|---|---|---|---|
| T01 | Spoofed/stale or reordered external observations; misleading replay | Fixed HTTPS public endpoint, GET, redirect rejection, UK/timestamp/depth/order validation, fail-closed sessions and gap reporting | High if source lies; no independent source or signature. One successful public capture verified in MVP_ACCEPTANCE.md; independent source remains unavailable. |
| T02 | Malformed, duplicate, huge or deeply nested JSON; denial of service or ambiguous values | Python byte limits, 64-level depth precheck, duplicate-key and nonfinite-number rejection; bounded DB payload; browser byte/count/depth-of-book limits and stricter UTC/numeric syntax | Browser native JSON parser still accepts duplicate keys (last value wins); browser results approximate and untrusted. No arbitrary hostile DB import. |
| T03 | Browser script injection or accidental network transmission of local imports | Text-only rendering, no third-party runtime scripts, local files in memory, CSP denies network connections and form submission, inline scripts and embedding child frames disabled, no-referrer | CSP is defense in depth, not protection against compromised same-origin scripts/extensions; meta CSP cannot enforce frame-ancestors. Deployment-header review required before embedding. |
| T04 | Local journal disclosure, overwrite or corruption | Exclusive creation, POSIX owner-only mode for new journal, default data directory gitignored, bounded validation; no page persistence | Existing files and parent directories are not changed. OS ACLs and backups remain operator responsibilities; abrupt termination may leave an incomplete journal. |
| T05 | Malicious workflow/action, dependency or repo modification | Read-only workflow token, checkout credentials not persisted, no pull_request_target, action ref pins resolved from upstream v4/v5 refs; CI timeout; pinned Playwright version | Pins freeze selected code, not trust. CI package versions pinned in v0.9; browser/system dependencies and packages are not fully hash-locked or independently reviewed. Review pin updates deliberately. |
| T06 | Bot or owner account compromise / bypass | Protected main with PR and CI gate was previously verified; no bypass granted in that audit. Human controls merge. | Rules and bot permission rechecked in v0.9; recheck before release; MFA, recovery and owner session security remain owner responsibilities. |
| T07 | Manipulated or misread virtual outcomes | Sample/import labels, fixed assumptions and benchmarks, holdout caveats, chronology checks, explicit rejected-import messages retaining previous valid data | Journal checks do not authenticate the file or reproduce trades; sparse data, selection bias, approximate fills and false inference persist. No live execution. |
| T08 | Rate limiting, partial capture, network failures or hangs | Bounded foreground requests, per-request socket timeout, no retries or catch-up bursts, capture job time limit, incomplete capture fails artifact validation | Slow response can outlast socket timeout in aggregate; local capture requires operator interruption if hung. No uptime promises. |
| T09 | Cross-project integration widens privileges or data access | No integration in this MVP candidate. No cross-project tokens, secrets, or shared execution pipeline introduced. | Separate review required for integration, shared origin, routing, embeds or new permissions. |
| T10 | Mixed cached HTML and stale CSS/JS after a deployment; incorrect controls or old security behavior | v0.9.1 content-addressed full UI bundles, index references checked in CI, preserve prior bundles; browser regression rejects legacy-path requests | CDN or stale HTML may still show earlier whole versions; verify deployed bundle and behavior after merge. Live v0.9.1 theme and exact artifact import verified; repeat after the v1.0 root-entry change. |

| T11 | Wrong project entry point or navigation to an unexpected destination | Root dashboard and fixed relative navigation to ./docs/ and ../; no query-derived URL or script; restrictive CSP; nested project-path browser regression | A cached README or root redirect may still display until refresh; verify both routes after deployment. |

| T12 | Wrong or stale pair constraints/quotes; misleading affordability | Fixed UK GET paths, region and active GBP join, strict bounds/unique keys, synchronized capture window, exact BigInt increment arithmetic, assumed fee and rounded-up costs, historical labels | Public config has no independent authenticity guarantee or explicit resolved-region field; ticker row UK checked. Best-ask size and account-specific constraints unverified. No current order eligibility claim. |
| T13 | Scanner import injection or ambiguity; arithmetic abuse | Array-only format; reject all objects, invalid shape, duplicate symbols, overlong and deeply nested data, out-of-range decimals and timestamps; allow only bounded ASCII asset codes (including single-character codes), validate raw symbols before normalization; run dashboard parser before artifact upload; text-only table rendering; invalid imports retain previous valid data | Imported source cannot be independently authenticated; finite limits are defensive, not proof against all resource abuse. |
| T14 | Tutorial or rankings encourage real trading | Synthetic examples, descriptive sort labels and no predicted edge, no recommendations or execution controls; quizzes distinguish virtual results from actual trading | Users may still misinterpret estimates; no financial advice, no guarantee of comprehension. |
| T15 | Request amplification and partial scan | Fixed per-run limit: pairs + tickers + up to five sampled books, >=1.1-second interval after completed requests, no retries or automatic browser traffic, fail closed on failed request and expired scan | Multiple operator-triggered processes can still exceed the venue limit; stop manually and respect rate limits. |
| T16 | Dashboard/docs route mismatch or old cached entry | Fixed relative links, immutable full bundles shared by both pages, previous versions and legacy assets retained; nested-route regressions | Earlier cached root redirect may open docs first; both pages link to root. Deployment verification still required. |

| T17 | Monitoring amplifies request volume or creates false continuity | Manual foreground 2–12 rounds, 2 fixed public GETs per round, no depth; >=1.1 seconds within each scan, 5–60 seconds between completed rounds, no retries/schedule/background traffic; 5-minute manual three-round workflow, read-only permissions; dev-only acceptance appended to existing scanner dispatch sequentially after an additional 2-second pause (11 GETs total) | Multiple sessions can exceed the venue limit; local collection requires operator interrupt if hung. No uptime/availability guarantee. |
| T18 | Imported monitor window misleads about quote coverage or historical spread | Array-only <=2 MB and <=12 scans, <=500 unique markets, strict GBP/UK and same v1.1 constraints, reject depth and timestamp duplication/order, missing quotes never imputed, exact Python/BigInt midpoint spread, median and nearest-rank P90; render text-only and bounded meters, no ranking | Source unauthenticated; visible historical data may be stale, selection biased and sparse. P90 on tiny sample is descriptive only. |

## Evidence and review checklist

- Offline Python adversarial fixtures: ambiguous keys, nonfinite/oversized or
  deeply nested data, malformed/oversized journal and database payloads,
  bounded decimal config and new journal POSIX permissions.
- JS adversarial tests: mixed markets, duplicate observations, invalid
  numeric and non-UTC timestamp syntax, impossible dates and invalid journals.
- Desktop/mobile Chromium smoke: denied same-origin fetch and inline script,
  valid import and reset, invalid import keeps visibly identified prior dataset,
  no automatic external requests or horizontal page overflow.
- Workflow test checks read-only permission declaration, nonpersisted
  credentials and 40-character action pins; code review still required.

## Release decision

Do not label v1.0 or integrate until v0.9 acceptance records:

- [x] Owner accepted the documented residual risks and authorized release-PR preparation (20 December 2026).
- [x] Clean CI at merged v0.9.1 head and verified live Pages deployment.
- [ ] Clean v1.0 release-candidate CI and root-entry deployment check.
- [x] Current main ruleset, required checks and no-bypass status independently
  confirmed; confirm bot remains write-only, not admin.
- [x] Manual public capture succeeds, artifact passes shape/coverage checks,
  imports locally into Pages with no automatic network requests.
- [x] Dependency and pinned action review; document residual trust in toolchain.
- [x] Clear educational-only scope; no secret or live order path and no
  profitability or source authenticity claim.
- [x] Human acceptance of documented residual risks; release PR preparation authorized.
- [ ] Owner review/merge and final release publication decision after deployed-root verification.

**Stop ship:** any unexpected network destination or private/authenticated API,
credential exposure, journal upload, ability to place orders, known exploitable
high-impact vulnerability, unsafe data/permission change or failing required
test. Revisit the model whenever introducing new integrations, data sources,
permissions, dependencies, domain/hosting changes, accounts or order paths.
A successful CI run does not remove these gates. The v1.1 public scanner
acceptance gates and residual risks are in [V11_ACCEPTANCE.md](V11_ACCEPTANCE.md).

## References for hardening rationale

- GitHub Actions secure use: https://docs.github.com/en/actions/reference/security/secure-use
- CSP directive behavior: https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Content-Security-Policy
- CSP connect-src: https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Content-Security-Policy/connect-src
