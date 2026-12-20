# NanoTrade v1.0 candidate — MVP acceptance evidence

**Decision: v0.9.1 technical acceptance passed; owner accepted documented residual
risks and authorized preparation of the v1.0 release PR on 20 December 2026.**
Root entry fix and clean candidate CI, owner merge, live root verification and
release decision are still required. This record is not an independent security
certification or approval to connect private services.

## Evidence from v0.8 main

Audit performed 20 December 2026 on main commit
`3006f535831e42fbacc9a1439346748d74408282` (merged PR #8).

| Check | Result / evidence |
|---|---|
| Post-merge CI | [Run #31](https://github.com/jonesydotexe/nanotrade/actions/runs/50563089057): success. |
| Deployed page | [Research lab](https://jonesydotexe.github.io/nanotrade/docs/) loaded; replay, five strategies, holdout and paper journal visible. |
| Main ruleset | [protect-main](https://github.com/jonesydotexe/nanotrade/rules/30013645) active, targets default main, requires PR and GitHub Actions `test`, disallows force pushes/deletion; Settings confirms bypass list empty. Required approving reviews is 0; owner manually reviews each PR, not an enforced independent approval. |
| Bot authority | GitHub collaborator API returned write for alexj-bot; repository permissions push/pull true, admin/maintain false. No permission changes. |
| Live public capture | [Run #1](https://github.com/jonesydotexe/nanotrade/actions/runs/50563197617) on main succeeded: 13/13 public GET attempts, stored 13, zero duplicates; export and artifact upload succeeded. No API keys, private data or orders. |
| Artifact integrity | Artifact ID 17340500856, zip 1,603 bytes, SHA-256 `c74800c358ee2d47612e1de9a3710d89e3105c28fc8cfd8ea7d39edc3c0571e3` matched downloaded bytes. Single history.json (14,290 bytes), SHA-256 `4786304143587d8f00ee10d3efb9d488ebb3fbe22fc755671b190452e7129bac`. Artifact expires after 3 days, no raw captured history committed. |
| History validation | Exact artifact validated in Python and JS: BTC-GBP, UK, 13 unique chronological observations, 63.464-second span, 5.2985 s median interval, 5.32 s max interval, zero gaps over 300 s, median spread 4.02 bps. |
| Live page import | Actual captured JSON chosen through the deployed page's local file picker. Source changed to Imported history · BTC/GBP; 13 observations, all five comparison rows, 4.02 bps median spread, explicit insufficient holdout data (9/4). The page reported no upload. No private files imported. |

These observations validate technical connectivity and integration, NOT a
profitable edge, complete market coverage, authenticated price provenance, or
real-time order execution. The 13 observations are insufficient for full
holdout. The 48-observation synthetic fixture exercises that feature in CI;
a live 48-observation capture is optional, and is not statistical validation.

## v0.9 candidate changes

- Add a System / Light / Dark theme selection with themed charts and both
  replay and journal views. No stored theme preference; System is the default.
  Theme switching must not change experiment data or security controls.
- Refresh the CI/browser toolchain and preserve the existing security boundary.
- No new runtime dependencies, private exchange endpoints, trading capability,
  new secrets, network requests from the browser, domain or integrations.

### Dependency review and residual risk

The runtime Python imports were reviewed (standard library only) and the static
JS modules import only project-local code. Workflow manifests use read-only
contents permission, no checkout credential persistence, no pull_request_target,
bounded run times and full SHA pins. The v0.8 job logs warned about deprecated
Node 20 actions. The v0.9 candidate resolves exact official upstream tags/
commits and checks their action manifests for Node 24 and existing inputs:

| CI / capture tool | Candidate pin |
|---|---|
| actions/checkout | [v7.0.1](https://github.com/actions/checkout/tree/3d3c42e5aac5ba805825da76410c181273ba90b1) |
| actions/setup-python | [v7.1.0](https://github.com/actions/setup-python/tree/6d4fd22b20465ccc0f7354476588e8df7c9ca0e0) |
| actions/setup-node | [v7.1.0](https://github.com/actions/setup-node/tree/949feb2413d6458794dcd2491c4babbbce0c15c1) |
| actions/upload-artifact | [v6](https://github.com/actions/upload-artifact/tree/b7c566a772e6b6bfb58ed0dc250532a479d7789f) |
| Playwright | [1.65.3](https://github.com/microsoft/playwright-python/tree/ac446742fb7703105365fa01ace4e9a8023175f2), CI only; transitive greenlet 3.5.6 as listed in upstream requirements.txt. |

Use binary-only installs, exact package versions, no implicit dependency
resolution, and pip check. No npm package install or caching. Actions and
Python test-package versions are pinned; this is not a hash-locked,
independently audited dependency graph. Runner image, CPython/Node patches,
system packages, GitHub Pages builder, Playwright browser downloads and
bundled action/driver dependencies remain trusted inputs. Upstream actions'
entire implementation and historical vulnerability advisories have not been
exhaustively audited. Review pins and advisories before upgrades; never treat
a passed test as absence of vulnerabilities.

References: [GitHub Actions secure use](https://docs.github.com/en/actions/reference/security/secure-use),
[Playwright Python upstream dependency metadata](https://github.com/microsoft/playwright-python/blob/ac446742fb7703105365fa01ace4e9a8023175f2/requirements.txt).
No vulnerability-free claim.

## Post-merge v0.9 audit (20 December 2026)

Main `bc44f8cfb655d675fdc5a5267218aa24960e71c1`, PR #9 merged.

| Gate | Result / evidence |
|---|---|
| Post-merge CI | [Run #35](https://github.com/jonesydotexe/nanotrade/actions/runs/50564668552): success, all required tests passed. |
| Pages deployment | [Deployment #7](https://github.com/jonesydotexe/nanotrade/actions/runs/50564667607): build/deploy jobs succeeded. **Live browser failed theme acceptance**: refreshed HTML showed new Theme control; selecting Dark left the page light. Inspection showed cached styles.css had no data-theme rule and the root had no data-theme attribute. Do not infer coherent assets from successful deployment. |
| Authority | Settings still show protect-main Active, target default main, deletion/force-push restriction, required PR, required test and empty bypass list. Bot collaborator permission write; admin/maintain false. No settings changed. |
| Repeated capture | [Run #2](https://github.com/jonesydotexe/nanotrade/actions/runs/50564732777) on merged v0.9: success with updated pins, 13/13 GETs, stored 13, zero duplicates, 13 exported. |
| Artifact | ID 17340681842, ZIP 1,320 bytes; SHA-256 `4bda2f029748b0662ba366e6c14bc3d7ec260dfabe086545d1039c28e2f12519` matched downloaded bytes. Single history.json, 14,289 bytes, SHA-256 `e822e374f6c3fab1aeb2ce3e24f34068905e52194eee9d666534d0226ea410a8`. Artifact expires 23 Dec 2026. No raw history committed. |
| Data validation | Python and JS passed: 13 unique BTC-GBP UK observations; span 62.777 s, median gap 5.2305 s, max gap 5.303 s, no gaps >300 s, median spread 3.92 bps; all five comparisons computed locally. Live import of this exact artifact is pending coherent v0.9.1 deployment. |

### v0.9.1 remediation

Serve the four UI assets together from an immutable content-addressed
directory generated by `python tools/bundle_ui.py --write`.
The index uses the new bundle's concrete paths rather than mutable legacy URLs;
relative ES module imports remain inside the same bundle. Existing files and
previous bundles stay available for older cached HTML. The fingerprint detects
changes for cache coherency; it is not a source authenticity signature.
CI checks generation, exact source parity, immutability and retained previous
bundles. Browser tests explicitly fail if any unversioned asset is requested,
and verify that all four assets originate from the one bundle. No CSP policy
weakening, new network destination, domain or trading functionality.

## Post-merge v0.9.1 audit (20 December 2026)

Main `7c009d0dd52f23fb7cc600fa3ac9389afecdbe87`, PR #10 merged.

| Gate | Result / evidence |
|---|---|
| CI | [Post-merge CI](https://github.com/jonesydotexe/nanotrade/actions/runs/50566914867) succeeded, including desktop/mobile browser and CSP regression tests. |
| Live Pages | Real /nanotrade/docs/ loaded bundle dc135e3babfa0df5317e. Explicit dark scheme and RGB (16, 23, 25), explicit light scheme and RGB (239, 242, 242), and journal/replay selection verified. |
| Exact public artifact import | SHA-256 of selected history.json matched the v0.9 capture above. Actual browser showed Imported history · BTC/GBP, 13 observations, 5.2 s median interval, no gaps over 300 s, 3.92 bps median spread, five policy rows, insufficient holdout (9/4). Journal opened its synthetic sample, then replay retained imported history. No account or private files used. |
| Authority | Settings show protect-main active, main target, empty bypass list, deletion/force-push restrictions, required PR and required test. Owner-side collaborator API gives alexj-bot write. No settings changed. |
| Owner decision | Owner explicitly accepted documented residual risks and authorized preparation of the v1.0 release PR. No automatic merge, live-order capability, integration, tag or release publication authorized by the preparation step. |
| Root entry | Owner found that /nanotrade/ rendered the README rather than opening the lab. Candidate adds a fixed relative script-free redirect and fallback link, leaves existing /docs/ route intact, and extends CI to the nested project path. Live root verification remains pending merge. |

## Release acceptance and rollback

Before v1.0:
- [x] Owner accepts documented residual risks and authorizes release PR preparation.
- [x] Fresh v0.9 CI succeeds (including theme desktop/mobile check and security regressions).
- [x] Owner merged v0.9 PR and post-merge CI succeeded.
- [x] Merged v0.9.1 after CI; verified actual Pages bundle, theme, replay and journal.
- [x] Repeat manual capture on merged v0.9 (new workflow pins) and validate artifact.
- [x] Imported exact v0.9 verified artifact into coherent v0.9.1 Pages; verified five policy rows using public data and no credentials.
- [x] Reconfirmed main rules and bot authority after v0.9.1 merge. Recheck after v1.0 merge.
- [ ] Fresh push and PR CI for the v1.0 root-entry candidate; owner merges after review.
- [ ] Post-merge CI and actual Pages root and direct URL resolve to the interactive lab.
- [ ] Owner explicitly authorizes release publication; no external integration or DNS changes.
- [ ] Begin separate v1.1 scanner milestone only once v1.0 is complete.

After any failure, stop the release, record the failing check, and fix via a
new draft PR. To roll back a merged regression, prepare a revert commit on a
reviewed branch, run CI and merge through protect-main; do not force-update
main or weaken rules. A previously valid artifact can be used offline for
diagnosis before it expires. Never enable private endpoints as a workaround.

Re-threat-model before integrations, embedding, new domains, credentials,
trade execution or other expanded privileges. No financial transaction
capability belongs in this MVP.
