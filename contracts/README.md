# B.LEAGUE CONTRACT HUB — 2026-27

Public site: https://big-sleep3.github.io/bleague-stats-hub/contracts/
Approved-staff portal: https://big-sleep3.github.io/bleague-stats-hub/contracts/staff.html

## Scope and evidentiary standard
- Box-score stats use the current B.PREMIER `../data/stats.json`. The public board also includes the separate 719-player league official opening-roster PDF snapshot spanning B.PREMIER, B.ONE and B.NEXT. No box score does not mean no disclosed contract.
- `contracts.json` contains public contract evidence for a subset of these players. The relevant source URL, announcement date, start/end season and explicitly named options are attached individually.
- **Unverified does not mean one-year.** An unspecified option is not an absence of an option. Do not infer a guaranteed year from PO/TO season. End-year 2030 means last listed season 2029-30.
- Club press releases are marked `sourceType: "club"`. Media articles are marked `sourceType: "media"` and require further primary confirmation.
- Player matching uses normalized club plus player name, not only name. Contract records not present in the published roster remain out of the UI.
- All values reflect the source publication and may be superseded by new releases. Recheck source with player/club before initiating negotiations.
- Data source entry is curated; **there is no automatic 26-club contract terms scraper**. Official stats update independently via the existing STATS HUB.
- Privacy: **never** put internal notes, agent contact data, salary or scouting opinions into `contracts.json` or GitHub.

## League-published official PDF baseline (2026-11-10)

- Official contract list: https://www.bleague.jp/files/user/2026-27_contract.pdf
- Official cap report: https://www.bleague.jp/files/user/2026-27_salary.pdf
- Official announcement: https://www.bleague.jp/news_detail/id=667333

The complete official opening-roster annex has 719 player entries across 55 clubs: B.PREMIER 350 players / 26 clubs, B.ONE 320 players / 25 clubs, B.NEXT 49 players / 4 clubs. Exact 2026-27 through 2029-30 season marks, page references, PO / TO / BOTH option types, and opening-registered but subsequently deregistered status are preserved in contracts/official-2026-27.json. Option years are not guaranteed years. A 2026-27 option mark is not a promise of a future deal or an available player.

The official salary report publishes 51 club-level opening-date fixed compensation aggregates (26 B.PREMIER and 25 B.ONE). The separate B.NEXT teams have no published salary aggregate. It does NOT publish personal salary figures. The 350 Premier players are grouped into six anonymous salary bands; do not infer a named player's band. Premier cap/floor: 8.0億/5.0億. B.ONE cap: 4.0億; floor 1.5億 for B.ONE-licensed, 1.0億 for B.NEXT-licensed clubs. Opening-date totals exclude later variable incentives; final totals expected Sept 2027.

Source importer: scripts/import_league_contract_pdfs.py (PyMuPDF), with validation of 719 names, 55 contract clubs, 51 salary clubs and six pay bands. GitHub Actions Import Official B.LEAGUE Contract and Salary PDF runs the script and publishes the JSON only after complete verification. The exact official source PDF SHA256 is retained; the import is deterministic and does not change STATS HUB numeric revision or notification watermarks.

The main public board merges 719 official opening-list contracts with current B.PREMIER player box-score stats. Newly added stats-roster players absent from the official PDF are marked as post-opening and have unknown contracts unless separately backed by a newer club release. Current player stats and historical opening rosters are NOT synonymous. Curated club announcements after 2026-11-10 may override the historical contract row in the active board while the original official PDF record stays unchanged.

The official PDFs do not provide registration-nationality classifications for every player; do not infer nationality or import private compensation/contact details into public GitHub.

## Experimental Salary Scenario Lab (NOT actual player salaries)

Public URL: https://big-sleep3.github.io/bleague-stats-hub/contracts/salary-estimate.html

**No observed individual salary labels exist for calibration.** This is a hypothetical annual
allocation of team budgets; it is not any named athlete's verified income or a
statistical confidence interval. Never enter private compensation information.

Official opening 2026-27 B.PREMIER contains 350 listed players and 26 team cap
aggregates. Current public B.PREMIER box scores are matched by verified player
and club identity. Removed opening-roster athletes are excluded from annual
allocation. Unmatched current stats use neutral scenario weights and much
wider bands; no PO/TO/year term infers player salary.

Official historical B.LEAGUE club financial statements:
- 2025-26: https://www.bleague.jp/files/user/about/pdf/financial_settlement_2025.pdf
- 2024-25: https://www.bleague.jp/files/user/about/pdf/financial_settlement_2024.pdf
- 2023-24: https://www.bleague.jp/files/user/about/pdf/financial_settlement_2023.pdf

The scripts/import_historical_payroll.py importer extracts the exact official
line 10 (トップチーム人件費) with source-page and PDF SHA256. Those values
INCLUDE coaches and staff, and may cover different fiscal year dates, so
they are NOT comparable directly to the current salary-cap figure.

The user chooses what fraction of the 2026-27 published fixed cap aggregate
is hypothetically allocated (default 84%; allowed 65-95%). Historical
personnel-cost level and recent change add only a bounded +/-6% contextual
modifier to this assumed pool, not a personal earnings observation.
Then a transparent weighted performance score based on MIN/G, PPG, RPG,
APG, STL, BLK, EFF/G and game-count reliability allocates the team pool.
Symmetric 50%/72% bands are arbitrary scenario spreads, NOT calibrated
uncertainty intervals. Public SNS and career history data have not been
automatically verified: the optional career and follower input controls
are manual what-if scenarios only, never persisted.

All downloads are explicitly marked UNVERIFIED_NOT_ACTUAL_PAY. Existing
stats revision history and notification watermark are never touched.

## Staff setup
- `staff.html` uses the existing Recruiting HUB Supabase project and only its public publishable key in `../recruiting/supabase-config.js`. It does not contain service-role credentials.
- Apply `contracts/schema.sql` in the existing Supabase project (already applied in this deployment).
- `bleague_contract_notes` has RLS, and reads/inserts/updates require approved `recruiting_staff` membership. Existing approved accounts, including invited staff, can log in.
- Add the **exact** `https://big-sleep3.github.io/bleague-stats-hub/contracts/staff.html` URL to Supabase **Authentication → URL Configuration → Redirect URLs**. The old University STAFF login redirect remains a separate authorized URL.
- Passwordless login does not create new users (`shouldCreateUser:false`); administrators must invite users separately and approve their UUID in `recruiting_staff`.
- The internal fields (priority, pipeline stage, target year, agent contact, internal contract questions, evaluation, next action) remain in the RLS-protected Supabase table. Public GitHub Pages displays no private notes.
- Last-write-wins when two staff edit the same player simultaneously. Confirm real multi-user browser syncing before production reliance.

## Updates
1. Check each team release, official league release, or reliable media report for contract term and option type.
2. Verify exact player + team from current `data/stats.json`, ensure announcement date/URL and option-year mapping are correct.
3. Update `contracts/contracts.json` only with evidence; leave missing terms `null` rather than guessing.
4. Browser tests are in `tests/test_contracts_browser.py`.

## Official announcement discovery (scheduled)

- `/.github/workflows/watch-contract-releases.yml` scans **twice daily at 09:00 and 21:00 Asia/Tokyo** using public official news archive pages and the B.LEAGUE public free-agent list. Results are summarized in [Official News Watch](./watch.html).
- `watch-sources.json` now lists all **26** B.PREMIER clubs' official news index URLs plus the league FA list. The configured count (27 sources) is not proof every site can be scraped on every run: `watch-state.json.sourceCoverage` records the successfully scanned sources.
- `watch-state.json` keeps seen official announcement URL keys, successfully scanned sources, per-club initialization and newly discovered review leads. The FIRST successful scan for each newly added official club creates a baseline, not a flood of historical articles. A changed free-agent list digest is a review event, not an availability claim.
- The watcher **never writes** `contracts.json` or any private Supabase record. Headlines cannot determine contract length, PO, TO, guarantees, or actual availability. A new release must be read and checked against player/team identity before terms are curated.
- `scripts/validate_bleague_contracts.py` checks field structure, HTTPS source references, year arithmetic, option seasons, uniqueness and related public roster references. It cannot confirm that an article actually says what a record claims.
- A ChatGPT scheduled review is active (twice daily). Verified contract terms are added separately after reviewing the original club release and passing the contract UI/validation tests. Newly added 14 club sources are not equivalent to 14 verified announcements. Watcher CI runs on PRs for tests only; it writes live `watch-state.json` only after main merges or on schedule.
