# Session Log

One entry per session. The `Next:` line is written before closing the laptop,
never at the start of the following session.

Entry `Sn` records plan item `S(n-1)`; its `Next:` line names plan item `Sn`.
The log is one ahead of docs/plan.md. Go by the plan item named, not the
entry number.

## S1 - 2026-10-25
Did: repo root confirmed correct; .env untracked; empty .gitignore found and
     populated (4th instance of the silent-gate pattern, ADR-010); AWS account
     created via "Sign up for AWS (new)" Builder ID flow rather than a classic
     account. Builder ID MFA set, project spend limit $20, $120 credits.
Blocked: no root user, so no root MFA and no IAM-access-to-billing toggle.
     AWS-managed SCPs on the project account are invisible to me.
Decided: sign up again via "Sign up for AWS (advanced)" for a classic root plus
     IAM account. Accept losing the $120; real spend is a few dollars a month.
Next: create the classic AWS account (alternate email or +aws alias), root MFA,
      enable IAM access to billing, $5 budget with 80% actual and 100% forecast
      alerts, region us-east-1. Then install Terraform and the AWS CLI.


## S2 - 2026-10-26
Did: classic AWS account created (036999274035, libertkanojerera@gmail.com),
     root MFA, IAM access to billing activated, $5 budget with 80% actual and
     100% forecast alerts, region us-east-1. IAM Identity Center enabled, user
     liberty with AdministratorAccess permission set, 4h sessions. AWS CLI v2
     and Terraform installed. aws sts get-caller-identity returns an assumed
     SSO role, no long-lived keys on disk.
Deferred: aws configure agent-toolkit (MCP server and skills), revisit around
     S6/S7 once the IAM and Terraform work is understood first-hand.
     Old Builder ID project at settings.aws.com still open, close it.
Next: terraform skeleton in infra/terraform/ with S3 remote state using native
      S3 locking (use_lockfile = true). Bootstrap with local state, then migrate.
      Write ADR-011 (AWS as substrate) and ADR-012 (DuckDB-first build order).

## S4 - 2026-10-27
Did: ADR-009 through ADR-012 written and committed. Terraform landing bucket
     applied: versioning, SSE, public access block, 90-day expiry plus 30-day
     noncurrent expiry, multipart abort at 7 days. Round-trip write/list/delete
     verified from the pah-admin role. Key layout documented in architecture.md.
Decided: plain resources rather than a bucket module. Two buckets differ enough
     (prevent_destroy vs lifecycle) that a module needs toggles for every
     difference. Extract if a third appears.
Next: plan S4, the IAM role Snowflake will assume. Scope the policy to the
      landing/ prefix only, leave the trust policy principal as a placeholder
      until DESC INTEGRATION in plan S56, and comment the circular dependency.

## S5 - 2026-10-30
Did: IAM role pah-platform-snowflake-storage-integration applied. Inline policy
     read-scoped to landing/ with an s3:prefix condition on ListBucket. Trust
     policy currently account root; snowflake_iam_user_arn and
     snowflake_external_id are null variables, so plan S56 is a tfvars change
     and an apply rather than a code edit. Verified trust policy has no
     sts:ExternalId condition yet, which is the expected pre-S56 state.
     ADR register rows 009, 010, 011 updated to Written.
Next: plan S5, Secrets Manager. One secret for the Snowflake key pair
      (populated at plan S55), one for Postgres. Refactor config loading so
      secrets resolve from Secrets Manager when AWS_PROFILE is set and from
      .env otherwise.

## S6 - 2026-10-30
Did: Secrets Manager containers for snowflake/keypair and postgres/app,
     7-day recovery window. Values deliberately out of Terraform, since
     aws_secretsmanager_secret_version writes plaintext into state.
     ingest/core/config.py resolves from Secrets Manager when AWS_PROFILE is
     set, .env otherwise; both branches verified to differ. First Python in
     the repo, so ruff/black/mypy finally ran and Passed rather than Skipped.
     docs/plan.md committed (it had never been saved to the repo; the README
     link was broken).
Fixed: use_secrets_manager used `is not None`, so AWS_PROFILE="" took the AWS
     branch. Now bool(). Empty-but-set env vars are common in CI.
Next: plan S6, GitHub Actions OIDC. Identity provider plus a role trusting
      this repo only, scoped to main and pull requests. Smoke workflow that
      assumes the role and lists the landing bucket. Closes gate G1.

## S7 - 2026-10-30
Did: OIDC provider and pah-platform-github-actions role. Trust policy scoped
     to main and pull_request on this repo only. GATE G1 CLOSED, aws-smoke
     green at f899677. PHASE 0 COMPLETE.
Debugged: sts:AssumeRoleWithWebIdentity denied for 4 runs. Cause was GitHub's
     immutable subject claims (April 2026): sub is now
     repo:<owner>@<ownerID>/<repo>@<repoID>:<context>, not the plain-name form
     every tutorial shows. Found by dumping the actual token claims in the
     workflow; no amount of inspecting the AWS side would have revealed it.
     Pinned the numeric IDs rather than wildcarding them. See ADR-014.
     Second failure was my own check: `aws s3 ls` exits 1 on an empty listing,
     so it could not distinguish "no objects" from "no access". Replaced with
     s3api list-objects-v2. ADR-010 again, this time in the verification.
Next: Phase 1, plan S7. ingest/core/http.py: requests session with tenacity
      retry, exponential backoff with jitter, structlog config, typed response
      wrapper. First real Python module.

## S8 - 2026-11-01
Did: ingest/core/log.py (structlog, JSON off-TTY, console on) and
     ingest/core/http.py: Session reuse, explicit (connect, read) timeout,
     retry on transient status only, exponential backoff with jitter,
     Retry-After honoured over computed backoff, frozen Response dataclass so
     sources are not coupled to requests. Verified 404 raises without retrying
     and 503 retries then raises.
Deviation: structlog config lives in ingest/core/log.py, not http.py. Logging
     is not HTTP-specific; the CLI and Dagster assets need it too.
Next: plan S8, ingest/core/landing.py. Parquet writer, batch UUID, partitioned
      key builder (landing/<source>/dt=/batch=/), manifest sidecar, S3 upload.

## S9 - 2026-11-01
Did: ingest/core/landing.py. Batch (uuid per run, Hive-style
     landing/<source>/dt=/batch=/ prefix), row_hash (canonical sorted JSON,
     provenance columns excluded), add_provenance, zstd Parquet parts via
     pyarrow, _manifest.json written last as a commit marker so a prefix
     without one is an incomplete batch. Round trip verified: wrote to S3,
     read back through DuckDB httpfs with provenance intact. Hash stability
     verified against key reordering.
Next: plan S9, ingest/core/state.py. Checkpoint read/write against a local
      DuckDB table now, META.INGESTION_STATE later. Written only after a
      successful load.

## S10 - 2026-11-01
Did: ingest/core/state.py. StateStore ABC with a checkpoint() context manager
     whose write sits after the yield, so a raising body has no write path at
     all. DuckDBStateStore with ingestion_state plus an append-only
     ingestion_state_history. Regression guard, overridable for a deliberate
     full refresh. Verified the failure path explicitly: advance() followed by
     an exception leaves the previous watermark intact.
     This is the corrected form of the Auto Loader stale-checkpoint bug from
     the Databricks build. Candidate for ADR-015 at S67.
Next: plan S10, CMS reconnaissance. Hit data.cms.gov by hand, document the
      response envelope, pagination parameters and filter syntax in
      docs/sources.md, save a sample to data/samples/. No extractor code.

## S11 - 2026-11-01
Did: plan S10, CMS reconnaissance. docs/sources.md rewritten with proper
     tables. No extractor code, by design.

Findings:
- One dataset UUID per release, no version parameter. 13 entries, 2013 to
  2024. Resolved at runtime from https://data.cms.gov/data.json rather than
  hardcoded; the same query is what the S44 sensor will watch.
- Envelope is a bare JSON array. No wrapper, no count, no next link.
- Every value is a string, including numerics and FIPS codes. Land as string,
  cast in staging at S25 with explicit empty-string handling.
- Suppression has three states and none is null: "", "#", "*". A row can
  carry claims and costs while its beneficiary count is withheld. "" means
  "not suppressed" in a flag column and "suppressed" in a count column, so an
  IS NULL check in staging would classify every row as unsuppressed.
- Page size ceiling is 6500, measured: 5000 -> 5000, 6500 -> 6500,
  6600 -> 6500, 8000 -> 6500. Row cap, not byte budget.
- 28,023,892 rows in the latest release. Server-side filtering mandatory.
- filter[Column]=Value CONFIRMED, exact match. Verified by contrast rather
  than assumption: unfiltered head is Abrysvo and Boostrix Tdap, filtered head
  is Orenitram Er. /data/stats respects the filter too.
- keyword= works as a broader fallback. column= does NOT accumulate across
  repeated parameters; syntax unresolved.

Gotcha: the first two filter probes returned nothing and I read it as an API
     rejection. It was curl treating [ and ] as a glob range: curl: (3) bad
     range in URL. Needs -g at the shell. No issue from Python, where
     requests URL-encodes the brackets.

Biggest find: the stored values are not the names anyone would guess. Brand is
     "Orenitram Er", not "Orenitram". Generic is "Treprostinil Diolamine", not
     "Treprostinil". Exact equality on either guess returns zero rows and the
     pipeline runs green reporting no PAH prescribing in the US. Same shape as
     ADR-002 on the Databricks build.

Wrote: ADR-015 (filter on Gnrc_Name against a version-controlled vocabulary,
     derive route from Brnd_Name, guard with an unknown-value keyword sweep).
     Route is a brand property, not a molecule property: treprostinil ships as
     Remodulin infusion, Tyvaso inhaled and Orenitram oral, and route is the
     dependent variable of research question one.
     ADR-014 expanded from a stub into the full immutable-claims story.

Still open, carried into S11: two UUIDs share the title date 2024-12-01 and it
     is unclear whether that date is the data period or the release date, so
     the year-to-UUID mapping is not yet trustworthy; result-set ordering
     stability without an explicit sort is unverified, and if unstable then
     offset pagination can skip or duplicate rows and the S13 idempotency test
     will fail intermittently; column= syntax; rate limits unobserved.

Next: plan S11, CMS pagination. ingest/sources/cms_part_d.py: offset and size
      loop with stride 6500, total from /data/stats with the filter applied,
      termination conditions. Resolve the ordering-stability question first,
      before writing the loop.

## S13 - 2026-11-02
Did: plan S12. DrugVocabulary (reads transform/seeds/drug_vocabulary.csv,
     shared with dbt), sweep_for_unknown_drugs (keyword sweep per molecule
     stem, raises on any pair absent from the vocabulary), _release_year from
     temporal rather than the title, land_release (filter per generic, tag
     _cms_release_year and _cms_dataset_uuid, one batch per release, manifest
     carries rows_per_generic). Landed 2023: 1,690 rows, verified by DuckDB
     read-back; pair counts reconcile against the generic-level counts.

Vocabulary established by sweeping all 13 releases: 12 pairs, 9 distinct
     generic names. Four patterns that would each break a naive build:
     a generic name moves between releases (Tyvaso filed under
     Treprostinil/Neb Accessories in 2013, Tyvaso Dpi under Treprostinil in
     2023); one brand carries several generic names (Veletri under both
     Epoprostenol Sodium and Epoprostenol Sodium (Arginine), the diluent
     inconsistently recorded); brand sometimes equals generic (authorized
     generics of Remodulin and epoprostenol); and Tyvaso Refill Kit is
     nebulizer supplies, not a drug, so a product_type column was added keyed
     off brand rather than generic.

Gotcha: aws configure export-credentials leaves AWS_ACCESS_KEY_ID and friends
     in the shell, and those take precedence over AWS_PROFILE in boto3. Once
     expired, writes fail with "refreshed credentials are still expired" while
     the SSO session is healthy. Unset all three, or export in a subshell.
     Recorded in sources.md.

For S25: exclude product_type='accessory' from claim counts. 4 of 1,690 rows
     in 2023, small but they are not prescribing events.
For S36: molecules need per-molecule validity windows, not a blanket
     all-four-every-year assertion. Selexipag absent before 2016; iloprost
     present 2013, absent 2023.

Next: plan S13, the idempotency test. pytest: run the 2023 extraction twice,
      assert identical row counts and no duplicate natural keys. Grain is
      (Prscrbr_NPI, Brnd_Name, _cms_release_year) per the S11 finding; confirm
      it holds across brands before asserting on it.

Byte-identical output: four separate runs produced part-0000.parquet at
     exactly 130,853 bytes and _manifest.json at 1,400 bytes every time. Row
     order, Parquet encoding and zstd compression are all reproducible, not
     just the row content. Only the batch UUID differs.

## S14 - 2026-11-03
Did: plan S13. Two-tier test suite. 17 unit tests with hand-rolled HTTP and
     S3 stubs (no moto, no network, run in CI); 5 integration tests marked and
     excluded by default, hitting the live API and real S3.
     Unit coverage: row hash stability across key order and across provenance,
     manifest written after data, batch prefixes never collide, write_part
     refuses empty input, iter_rows raises on both truncation and
     over-delivery, resolve_dataset collapses identical duplicates but refuses
     differing temporal, sweep raises on unknown vocabulary pairs.
     Integration: both runs return the same row count and the same row-hash
     set; natural key unique within a batch; no brand under two generics in
     one release; union across both batch prefixes deduplicates to one batch.

Settled: the natural key is (Prscrbr_NPI, Brnd_Name, _cms_release_year),
     verified across all eight pairs rather than the single brand measured at
     S11. Gnrc_Name is NOT needed. This is fct_claims' unique_key at S32.

Proved the suite can fail: broke row_hash to include provenance, confirmed
     test_row_hash_ignores_provenance_columns failed with a hash diff, then
     reverted. ADR-010 discipline — a suite that has only ever passed has not
     been shown capable of failing.

Fixed: DEFAULT_VOCABULARY_PATH was CWD-relative, so it resolved only from the
     repo root and errored under pytest from tests/. Now anchored with
     Path(__file__).resolve().parents[2]. Would have broken Dagster at S39 and
     CI at S50, both of which run from elsewhere. Same family as the
     September git-root bug: works from one directory, fails from another.

Next: plan S14, NPPES reconnaissance. Response shape, 404 behaviour, observed
      rate limits, sample into data/samples/. No extractor code.

## S15 - 2026-11-04
Did: plan S14, NPPES reconnaissance. docs/sources.md gains an NPPES section;
     data/samples/nppes_sample.json holds a found and a not-found response.

Findings:
- version param is mandatory; omitting it or passing 9.9 both return
  {"Errors": [{"description": "Unsupported Version", ...}]} rather than
  falling back. Errors arrive in the body, so http.py cannot be relied on to
  raise.
- Envelope is {"result_count": N, "results": [...]}. One record per NPI, no
  bulk endpoint, so enrichment is one request per distinct NPI.
- Not found is HTTP 200 with result_count 0, NOT a 404. The dead-letter path
  at S16 therefore lives in nppes.py keyed on result_count, not in the HTTP
  layer. ADR-010 family: at the transport layer a miss and a hit are the same.
- taxonomies is an array with a `primary` boolean. Observed record has one
  entry. Unresolved: what to do when none is primary or several are. Picking
  [0] would silently misclassify specialty, the independent variable of
  research question one. Must settle before S29.
- addresses is an array with address_purpose LOCATION | MAILING. Use LOCATION.
  postal_code is unformatted ZIP+4 with no hyphen; truncate to 5 for joins.
- Rate: 30 sequential requests in 3.50s, all 200, no throttling. ~8.6 req/s.
  Concurrent ceiling deliberately not probed.
- Workload: 1,100 distinct NPIs across 11,830 rows, so a full pass is ~2 min.
- All 1,100 NPIs are individuals. No NPI-2 organisations in the PAH
  prescriber set, so that branch will be untested by this data.
- No history in the API. basic.last_updated says when a record changed, not
  what it was. Observed record last changed 2020-12-04.

Decided: SCD2 at S30 snapshots CMS-derived attributes, not NPPES. Prscrbr_Type
     varies across 11 release years in data already landed, giving genuine
     deltas, and it is the specialty field the research question uses. NPPES
     stays a point-in-time enrichment. Mechanism: run the snapshot once per
     release year in sequence to build the history.

Next: plan S15, ingest/sources/nppes.py. Batched NPI lookup with a
      token-bucket throttle at or below 8.6 req/s, result_count branch for
      misses, handle NPI-1 and NPI-2.

## S16 - 2026-11-06
Did: plan S15. ingest/core/throttle.py (TokenBucket, monotonic clock, burst to
     capacity then settle to rate) and ingest/sources/nppes.py: one request
     per NPI, result_count branch for misses, Errors-in-body check, flatten to
     a row with _raw_response retained as canonical JSON. 19 new unit tests.
     Full run: 1,100 NPIs at 5 req/s in ~4 minutes, 1,095 found, landed to
     landing/nppes/dt=2026-11-06/batch=a3e7ecfb.
     Join verified: 1,100 CMS NPIs, 1,100 matched, 1,095 enriched.

Design calls:
- Flattened at landing with _raw_response kept. The two judgment calls
  (which taxonomy is the specialty, which address is the practice location)
  belong in tested code, not re-expressed in SQL per model. Nothing is lost.
- Taxonomy resolution: one primary -> take it; single taxonomy with no
  primary -> take it; otherwise pick the lowest code deterministically and
  set taxonomy_ambiguous. Deterministic so re-runs agree and the idempotency
  guarantee holds. Never a silent pick.
- Throttled at 5 req/s against a measured ceiling of ~8.6. Free public
  service, 1,100 requests, the difference is two minutes.

Measured:
- 60% of providers carry several taxonomies (30 of 50 sampled), but
  ambiguous_taxonomy is 0 across all 1,100. The primary flag is reliable in
  this dataset without exception, so the fallback is defensive code covered
  only by unit tests. Do not claim it handles a case the data contains.
- 5 of 1,100 NPIs are absent from NPPES: 1255345963, 1275615494, 1487613089,
  1598772931, 1659374593. All prescribed in the 2023 release. Absent from the
  registry as of today, three years later. Deactivation is likely but cannot
  be distinguished from "never registered" with one release year landed.
  Open until the backfill at S19.

Fixed: _primary_taxonomy's ambiguous branch returned the sorted list while
     every other branch returned a dict, violating its own signature. mypy
     would have caught it once staged; it was masked by an isinstance guard
     in flatten. Both removed, regression test added.

Corrected an assumption: the landing zone holds the 2023 release SEVEN times
     (S12 landing plus six integration-test runs). 7 x 1,690 = 11,830, which
     is the row count we had been reading as eleven years of data. Only 2023
     is landed; twelve release years remain. The 1,100 NPIs and the specialty
     distribution are single-year figures.
     Consequence for S23: _sources.yml cannot glob the landing zone naively.
     Staging must deduplicate on (Prscrbr_NPI, Brnd_Name, _cms_release_year)
     or select the latest batch per release year. The landing zone is
     deliberately append-only; the staging layer owns deduplication.

Stray: a copy of test_both_runs_produce_identical_source_row_hashes had been
     duplicated into tests/test_landing.py, unmarked, where it ran in the
     fast

## S17 - 2026-11-08
Did: plan S16. ingest/core/cache.py (JsonCache on DuckDB, namespaced, TTL
     30 days) and NPPES resilience in iter_lookups.

Three outcomes, not two, each handled differently:
  found   -> cached, nppes_found=True
  miss    -> cached (negative), nppes_found=False, nppes_error=''
  failure -> NOT cached, nppes_found=False, nppes_error set, run continues
Caching misses stops the 5 unfound NPIs being re-queried every run. Not
caching failures means a transient error retries next run instead of becoming
a hole that lasts the TTL.

Failure tolerance: a per-NPI exception is caught, recorded and yielded, so one
     bad lookup no longer discards the other 1,099. Bounded by a 5% failure
     ceiling checked after 50 attempts, so a batch where most lookups errored
     aborts rather than landing with a valid manifest and reading as a quiet
     period. ADR-010.

Measured: 100 NPIs, run 1 19.1s, run 2 1.0s, 100 cache hits, zero network.
     The remaining second is 10ms per cache read from opening a DuckDB
     connection per get - deliberate, same single-writer reason as the
     checkpoint store. At 1,100 NPIs that is ~11s of overhead. A get_many()
     doing one WHERE key IN (...) would collapse it if the NPI count grew an
     order of magnitude. Known cost, named remedy.

Deviation: no dead-letter table. It would duplicate state already in the
     landed rows, where nppes_error <> '' identifies every failure, queryable
     by dbt with batch and timestamp attached. And because failures are not
     cached, the retry a dead-letter table usually drives already happens
     automatically on the next run. The dead letter is a query, not a table.

Also: separate cache.duckdb from the checkpoint store. The cache is
     disposable, the checkpoint is not; sharing a file would mean you cannot
     throw away one without risking the other.

Fixed: manifest had `failed` and `errored` as the same expression. Replaced
     with found / missed / failed, which are three distinct outcomes, so
     requested == found + missed + failed is an invariant S36 can assert.
     _primary_taxonomy now uses min() rather than sorted()[0] - same
     semantics and determinism, O(n) not O(n log n). Ruff flagged it.

Next: plan S17, synthetic patient events. Finish infra/postgres/seed.sql and
      the generator: 5,000 patients, event timestamps, copay tier, initial
      route, prescriber NPI drawn from the CMS set so the join resolves.

## S18 - 2026-11-09
Did: plan S17. infra/postgres/docker-compose.yml, seed.sql, generate.py.
     Loaded 5,000 patients and 77,192 events into Postgres.

Design: the hazard is designed, not incidental. Each patient's time to
     discontinuation is drawn from an exponential whose rate is modulated by a
     proportional-hazards term built from TRUE_COEFFICIENTS, declared in
     generate.py and version-controlled. Route, copay tier, age band and
     prescriber specialty all participate. Prescriber NPIs come from the
     landed CMS set and specialty from the landed NPPES enrichment, so the
     synthetic cohort joins to real data and specialty genuinely affects the
     outcome rather than being decorative.

     That makes the ground truth knowable. S46 asserts the fitted Cox model
     recovers each coefficient within its confidence interval, which is a far
     stronger test than a concordance index: a C-index can look respectable on
     a model that has learned nothing in particular, whereas recovering a
     known log hazard ratio cannot happen by accident.

Correction to plan S46: "concordance index asserted near 0.647 as a regression
     check against the Databricks build" is not achievable. That number came
     from a different synthetic cohort generated by a different script, so
     asserting on it would be asserting on a coincidence. The regression check
     is against TRUE_COEFFICIENTS, plus whatever C-index this seeded cohort
     produces, pinned once measured.

Watermark: schema carries both event_timestamp (when the clinical event
     happened) and created_at (when the row arrived). Incremental extraction
     at S18 watermarks on created_at. A business timestamp as a watermark
     silently drops late-arriving records: a fill recorded Tuesday for a
     Friday dispense is already behind a watermark set from Friday's events.
     The plan item for S18 says event_timestamp; it is wrong. ADR-018 still
     to write.

Cohort: 1,100 prescribers (47% pulmonology), 5,000 patients, 3,727
     discontinued, 1,273 censored (25%), 77,192 events. Censoring came in
     below the 30-45% target band and was deliberately NOT tuned - 3,727
     events is ample power for seven coefficients and 25% still exercises the
     censoring machinery. Adjusting the generating process to hit a cosmetic
     target risks disturbing something that works.

Verified: copay gradient is monotonic in raw means - 16.1, 15.6, 13.2, 11.8
     against designed coefficients 0, 0.15, 0.35, 0.55. Crude hazard ratio for
     inhaled is 1.27 against a designed 1.28.

Investigated: parenteral's crude HR came out 0.909 against a designed 0.705,
     2.6 standard errors out. Re-running the generator at n=50,000 gave 0.748,
     converging as sampling error shrinks. The generator is correct.

     The residual ~1.8 SE gap has a known cause: the hazard ratio is
     non-collapsible. The crude events-per-person-month ratio estimates a
     MARGINAL hazard ratio averaged over the other covariates; TRUE_COEFFICIENTS
     are CONDITIONAL. The marginal estimate is biased toward 1, because the
     surviving population in the lower-hazard arm is less depleted of frail
     individuals and carries a higher average hazard than proportionality
     predicts. Observed direction matches: 0.705 conditional appears as 0.748
     marginal. Only the adjusted Cox fit at S46 estimates the designed
     quantity. Noted in the generator docstring so it does not read as a bug.

Lesson, and the one worth carrying: the first diagnostic I ran was mean
     observed follow-up by route, which showed parenteral as SECOND longest
     rather than first and looked like a broken generator. Mean follow-up is
     biased under administrative censoring and the bias is worst for the
     longest-surviving group - parenteral's true mean of ~37 months against
     ~33 months of available follow-up means the calendar, not the hazard,
     caps most of them. Acting on that diagnostic would have meant "fixing" a
     generator that was right. The metric was unsuitable, not the data.
     Same discipline as ADR-010, applied to statistics rather than tooling.

Gotchas:
- POSTGRES_PASSWORD is baked in when Postgres initialises an empty data
  directory. Changing .env and restarting does nothing; docker compose
  down -v is required. Costs an hour if you do not know it.
- Connection failed with "password authentication failed" because the dual-
  path config routed to Secrets Manager (AWS_PROFILE was set) where the
  placeholder "CHANGE_ME" from plan S5 had never been replaced. The config
  worked exactly as designed; the AWS branch had simply never held a real
  value. Both .env and the secret now carry the same generated password.
- infra/ was outside the pre-commit scope (^ingest/ only), so generate.py got
  no linting or type checking. Extended to ^(ingest|infra)/.*\.py$. Same class
  of gap as ADR-010: a control that cannot see the files it is meant to check.

Next: plan S18, ingest/sources/app_postgres.py. Incremental extraction on a
      created_at high-water mark using the checkpoint store from S9. Land to
      S3 as a third source. Write ADR-018 on the watermark choice while the
      reasoning is fresh.

## S19 - 2026-11-10
Did: plan S18. ingest/sources/app_postgres.py: incremental extraction of
     patients and patient_events, each with its own checkpoint. Server-side
     cursor with itersize 10,000 so the client never buffers the full result.
     Parts of 50,000 rows.

     First run: patients 5,000 (1 part), patient_events 77,192 (2 parts).
     The project's first multi-part batch - write_manifest has supported it
     since S8 and had never been exercised.
     Second run: no_new_rows and state.not_advanced for both. That pair is
     the incremental claim.

ADR-018 implemented and enforced:
- Watermark reads created_at, never event_timestamp.
- Upper bound is now() - interval '1 minute', evaluated by the DATABASE so
  the comparison uses one clock. A client-side bound adds host skew as a
  second source of the same bug.
- The watermark advances to max(created_at) of rows actually landed, not to
  the query bound. The gap between the two is where a late-committing
  transaction lands.
- No rows means no advance. An empty result is evidence of nothing.

Three integration tests, and the middle one is the point:
- a late-arriving row (event_timestamp 2019, created_at 5 min ago) IS
  extracted;
- an event_timestamp watermark WOULD have missed it - asserting the rejected
  alternative fails is what makes ADR-018 enforced rather than opinion;
- the safety lag holds back a row inserted moments ago.
On well-behaved data both watermark choices give identical results, so
without these the two implementations are indistinguishable.

Observed under a real failure: the first extractor run died inside write_part
     on expired credentials. The checkpoint did not advance (the write sits
     after the yield) and no manifest was written, so there was no prefix for
     downstream to mistake for a complete batch. Both guarantees held against
     an unplanned failure rather than a simulated one.

Watermark asymmetry worth knowing: patients advanced to 2026-11-09 (real
     wall-clock, DEFAULT now() fired because COPY omitted created_at) while
     patient_events advanced to 2024-01-01 (synthetic, the generator backdates
     created_at to event time + 1-2 days). Different ingestion-time semantics
     per table; the events table is the more realistic of the two.

Test hygiene: an integration test that mutates shared state must clean up on
     the FAILURE path, not just on success. A run that died before cleanup
     left event_id 999000002 behind and every later run then failed on the
     primary key rather than on the property under test - a misleading error
     that looks like a bug in the thing being tested. Cleanup now sits in a
     finally, and each test deletes its id before inserting.

Fixed permanently: a `withaws` shell function runs a command with exported
     credentials in a SUBSHELL, so they never leak into the parent. Third
     occurrence of "Credentials were refreshed, but the refreshed credentials
     are still expired" - env vars outliving their session and shadowing
     AWS_PROFILE for boto3.

Next: plan S19, ingest/cli.py. One entry point, three subcommands,
      --full-refresh and --dry-run. Then the multi-year CMS backfill, which
      settles the open question about the 5 NPIs absent from NPPES.

## S20 - 2026-11-11
Did: plan S19. ingest/cli.py with cms, nppes, postgres and all subcommands,
     --dry-run and --full-refresh throughout, installed as `pah-ingest`.
     land_all_releases checkpoints PER RELEASE, so a crawl that dies on
     release nine resumes at nine. Third use of the checkpoint store with
     different semantics again - the watermark is a release year.
     releases_by_year keys on temporal endDate, not the title, and collapses
     the duplicate 2024 registration.

Ran the full backfill. 12 release years (2013-2024; the 13th catalog entry
     was the 2024 duplicate), 2,239 distinct NPIs, 22,701 landed rows. That
     row count is inflated by ~8 copies of the 2023 release from earlier runs
     and tests; distinct source rows are roughly 10,900. Staging deduplicates
     at S23.
     NPPES re-run: 2,239 rows, 2,220 found, 19 missed, 0 failed, entirely
     from cache - 56 seconds against ~7.5 minutes of live requests.

Settled the question open since S15. 19 NPIs appear in CMS and return
     result_count 0 from NPPES. They are DEACTIVATED registrations, not
     errors. The decisive case is 1598772931, which billed Medicare in every
     release year from 2013 to 2024: CMS validated that NPI at claim time for
     eleven consecutive years, so it certainly existed. NPPES excludes
     deactivated NPIs entirely rather than returning them with an inactive
     status, which makes deactivation indistinguishable from non-existence at
     the API level. Five are 8-11 year prescribers, nine are 2-6 years, five
     are one year.

     The general point, and it is the one worth carrying: the dimension is
     not a superset of the fact table's keys and cannot be. Historical claims
     reference providers who have since left the registry. Retrospective
     justification for the left join with nullable enrichment (ADR-017) and
     for rejecting NPPES as the SCD2 source at S14 - snapshotting a registry
     that silently drops members would record deletions it cannot explain.
     S29's specialty grouping must tolerate a null taxonomy.

Added: ingest/core/duck.py. boto3 resolves the SSO profile and hands DuckDB
     the concrete session credentials, so reads of the landing zone no longer
     need credentials exported into the shell. Retires the `withaws` dance and
     the stale-environment failure that broke three runs. generate.py's
     load_prescribers should be retrofitted to use it.

Next: plan S20, observability. Structured logging to an ingestion log table:
      rows read and written, duration, batch id. Audit provenance columns
      across all three sources for consistency.

## S20b - 2026-11-13
Did: plan S20, blocks 2 to 4 of 5. ingest/core/runlog.py: ingestion_log in
     the state DuckDB file, one row per attempt (success, no_new_rows,
     failed). rows_read counted where rows arrive, rows_written from landed
     parts, monotonic duration, run_id injected and bound into structlog
     contextvars. checkpointed_attempt() is the only place the nesting is
     written: attempt outside, checkpoint inside, so success means landed
     AND checkpointed. 11 unit tests; three mutation checks each turned the
     right test red (nesting swapped, _finalise_status moved out of the try,
     bare raise deleted). Wired through cli.py and all three sources. A clean
     exit that cannot be recorded truthfully writes a failed RunLogError row
     before raising; CMS discovery failure and the NPPES NPI read also leave
     failed rows.

Fixed: S20 audit finding 3. _file_name held the bare part name, which every
     batch shares; now the full object key. Test writes through FakeS3 and
     reads the Parquet back; proven able to fail.

Live runs: cms (no_new_rows, checkpoint 2024), postgres --full-refresh
     (5,000 and 77,192 rows, 1 and 2 parts), postgres (two no_new_rows),
     nppes (2,239 rows, all from cache, 19 missed). Six rows, rows_read equal
     to rows_written on every success. Every stderr line carries run_id and
     attempt_id, including landing and state lines that know nothing about
     the run log.

Reconciliation: tonight's three success batches match their manifests.
     Only landed_not_logged remains, all pre-S20: cms 19, nppes 3, postgres
     1 each. CMS 19 is consistent with 11 releases landed once plus 8 copies
     of 2023 (S12, integration tests, the S19 backfill): finding 1, counted.
     Finding 4 is in the bucket: all 2,239 NPPES rows landed tonight came
     from cache and carry tonight's _ingested_at.

Decided (ADR-019, drafted, not yet committed): sixth provenance column
     _extracted_at; underscore naming rule (drop _source_table, rename
     _raw_response); UTC-normalised row hashing; test landings under
     landing_test/ with their own lifecycle rule. All implemented at S21.

Corrected: mypy does not cover tests/; ruff and pytest --collect-only are
     the checks there. Block 1, the contract test, slipped and opens the
     next session.

Next: finish plan S20. Block 1, the provenance contract test (first run is
      the audit; compare with the predicted red list). Block 5: grep
      architecture.md before editing, strict-xfail tz test, save ADR-019.
      Then S21: provenance v2, then G2 (G2 slips to S22 rather than
      compress).

S20 audit baseline (contract test, first run): 11 failed, 10 passed, matching
     the prediction exactly. file_name_not_key: cms 22,701, nppes 5,578
     (1,100 + 2 x 2,239, the same 3 batches the reconciliation flagged),
     patients 5,000, events 77,192 (S19 batches only; Saturday's pass).
     No unpredicted findings.

## S21 - 2026-11-15
Did: finished plan S20 and plan S21 (provenance v2, ADR-019). Five commits:
     a078e41 contract test + architecture drift + ADR-019 (S20 blocks 1, 5);
     41f5d06 finding 2, UTC-normalised row hash (strict xfail flipped, then
     mutation-checked); a90da1c finding 5, _source_table dropped and
     _raw_response renamed _nppes_raw_response; 2ca7145 finding 4,
     _extracted_at as the sixth provenance column, cache hits carry their
     fetch time (mutation: removing one line turned both cache tests red);
     d069fd9 finding 1, integration tests land under landing_test/ with a
     7-day lifecycle rule (guard test fails with the conftest removed).
     67 unit tests, 30 integration tests collected.

Added beyond ADR-019: landing_root is Literal["landing", "landing_test"],
     so only prefixes with a lifecycle rule can be configured. Recorded in
     the ADR.

Unplanned: terraform apply for the lifecycle rule also tried to clear the
     GitHub OIDC provider's thumbprint (AWS fills one in when the config sets
     none). AWS restored it (ab9d0263...), so the plan drifted on every run.
     Fixed with lifecycle ignore_changes = [thumbprint_list] in
     iam_github_oidc.tf; plan now clean. aws-smoke passed on every push
     after the apply, so OIDC was unaffected.
     Lesson: the plan said 3 to change, not 1; that was the stop signal.

G2 moved to its own session by plan, not by slip.

Next: plan S22, gate G2, unhurried. Move the state file aside (.pre-g2),
      empty landing/, pah-ingest all, contract test all green,
      reconciliation zero, idempotency test then reconciliation again
      (still zero proves landing_test/ isolation), NPPES _extracted_at
      evidence. No landings before the wipe.

## S?? - 2026-11-??
Did: GATE G2. Moved the state file aside (.pre-g2), emptied landing/
     (~56 objects, 27 batches), pah-ingest all from zero in <time>.
     Landed: cms 12 batches / <n> rows (predicted 10,871), nppes 2,239
     (all from cache), patients 5,000, events 77,192. ingestion_log: 15
     success rows, one run_id, rows_read = rows_written throughout.
     Contract test 21/21. _extracted_at: nppes <n> from cache, others 0.
     Reconciliation zero before and after the integration suite (30/30);
     the idempotency test's batches landed in landing_test/ only.
     ingest/reconcile.py added, exits 1 on any anomaly. Tagged g2.
Next: Phase 2, dbt. Project config, dbt debug green on the duckdb target.

G2 nearly passed on a skip. First integration run: 25 passed, 5 skipped.
     The idempotency fixture read LANDING_BUCKET from os.environ, which .env
     does not populate, so the test skipped and the post-suite reconciliation
     was vacuous (nothing landed). Caught by the landing_test/ manifest count
     (0, predicted 2 or more). Re-run with the bucket set: 30 passed,
     landing_test/ 2 manifests, reconciliation zero. Fixed the fixture to read
     settings; the g2 tag moved to that commit. Gate runs now use -rs, so a
     skip prints its reason. ADR-010 again: a skip is not a pass.
Corrected estimate: the clean run took 2m51s, not 10 to 20 minutes.

## S22b - 2026-11-16
Did: Phase 2 opened, dbt project config. Correction first: transform/
     dbt_project.yml and profiles.yml were both empty. The September claim
     that profiles.yml already carried a duckdb output was wrong; both were
     written from scratch.

     Versions re-resolved with zero models (ADR-009 amendment): dbt-core
     1.12.7, dbt-duckdb 1.11.1, dbt-snowflake 1.12.5, duckdb 1.5.5
     unchanged. dbt v2 is now GA; declined again (DuckDB adapter in beta,
     bundled driver cannot load httpfs, sqlfluff templater incompatible).
     require-dbt-version enforces the v1 line.

     profiles.yml: duckdb dev target on data/warehouse.duckdb, its own file
     separate from the ingest state file (one writer per DuckDB file).
     dbt runs from the repo root with DBT_PROJECT_DIR and DBT_PROFILES_DIR
     set to transform. dbt_project.yml: staging views, ephemeral
     intermediates, table marts; schema routing via
     generate_schema_name_for_env (custom schemas on prod only, everything in
     the target's schema elsewhere). sqlfluff dialect snowflake -> duckdb
     (ADR-012 amendment).

     Toolchain check with a throwaway model, never committed: the sqlfluff
     hook failed on uppercase keywords (CP01 x2), the first time the dbt
     templater compiled this project; passed after the fix. dbt build landed
     ('dev', 'zz_toolchain_check', 'VIEW'): view proves the materialisation,
     dev rather than dev_staging proves the routing override. Dropped and
     deleted after.

     Also: *.duckdb.* ignored (an untracked backup was one git add -A from
     a public repo); transform/.user.yml ignored.

Next: sources. _sources.yml per source reading the landed Parquet through
      dbt-duckdb, freshness on _extracted_at. Opens with the S3 credentials
      question: DuckDB's credential chain could not read the SSO cache at S19.
      Each new shell: export DBT_PROJECT_DIR=transform DBT_PROFILES_DIR=transform

## S23 - 2026-11-17
Did: dbt sources over the landing zone. One source, landing, four tables, one
     source-level external_location template ({name} filled by dbt-duckdb).
     Credentials: DuckDB credential_chain 'env;sso' with the SSO profile
     named explicitly; works where S19's default chain failed, so nothing is
     exported into the shell. validation none, so parsing and linting need no
     AWS session.
     Commit marker enforced at the boundary, matched on the batch= path rather
     than the rows' _batch_id. Proven: an orphan copy of a committed part
     doubled raw NPPES to 4,478; the source still read 2,239.
     Counts through source() matched G2 exactly: 10,871 / 2,239 / 5,000 /
     77,192. Freshness on _extracted_at works over S3 (the README is silent):
     nppes, patients and events PASS, cms deliberately unchecked. 24 source
     tests pass. ADR-020.
Next: S24, seeds. drug_vocabulary.csv (already in transform/seeds, shared with
      ingest) and specialty_category_map.csv, with tests.
      Each new shell: export DBT_PROJECT_DIR=transform DBT_PROFILES_DIR=transform
      LANDING_BUCKET=pah-platform-landing-036999274035

## S24 - 2026-11-22
Did: plan S24, seeds. transform/seeds/_seeds.yml declares both seeds with
     column types and tests. drug_vocabulary: 12 rows, not_null on all five
     columns, accepted_values on molecule, route, product_type. Singular
     tests: pairs unique; every landed CMS pair is in the vocabulary
     (mutation: deleting Tyvaso Refill Kit fails with 1 row).
     tests/test_seed_contract.py holds the CSV header the ingest CLI reads
     to the column list dbt declares (mutation: extra column fails).
     specialty_category_map: 43 NUCC codes to 7 categories, generated from
     NPPES's own labels with a completeness check; unique, not_null,
     accepted_values; assert_every_found_provider_taxonomy_is_mapped
     (mutation: deleting 207RP1001X fails with 1 row). Category totals
     2,220 providers and 395,469 claims, matching the prediction.
     dbt data tests: 40 (24 source, 13 seed, 3 singular). Commit b7db0a6.
Deviation: no drug_route_reference.csv. Route has lived in drug_vocabulary
     at pair grain since S12; a second route seed would be a second source
     of truth. ADR deferred to S28, together with the decision on ADR-002's
     longest-prefix matcher.
Decided: specialty is the NUCC taxonomy code from NPPES, not CMS
     Prscrbr_Type. No default category; other and unspecified are mapped
     per code. Critical care (including 207LC0200X, anesthesiology) and
     sleep go with pulmonology; pediatric subspecialties (2080P0202X,
     pediatric cardiology) with pediatrics; geriatrics with primary care.
     advanced_practice is a profession, not a specialty, mirroring
     Prscrbr_Type so the comparison is like for like. The generator ran
     inline and is not committed: the CSV is the source of truth, and a
     new code is a hand-added row that the coverage test forces.
Finding: the source of specialty triples primary care's share of PAH
     prescribing (6,534 claims under NPPES, 20,275 under Prscrbr_Type).
     The Databricks build could only use Prscrbr_Type, so the port's answer
     to research question one will differ. Evidence in docs/sources.md;
     carry it into the migration write-up.
Gap: sqlfluff reported no files to check at commit time with three .sql
     files staged under transform/tests/; its files filter excludes them.
     The singular tests have never been linted. Fix at S25 block 0.
Gotcha: pre-commit run --all-files checks tracked files only, so new files
     get their first check at commit time. dbt test reports a failing row
     count, not the rows; --store-failures prints a query for them.
Open: S28. With route in the vocabulary and pair coverage tested in both
     directions, does the longest-prefix matcher still earn its place, as
     the spec's documented fallback, or does ADR-002 retire?
Next: plan S25, staging views, first of two sessions. Block 0 widens the
      sqlfluff hook to transform/tests/. Settle where the append-only
      landing becomes one row per natural key, and the casing convention
      for CMS's mixed-case column names.

Block 0 (done 2026-11-22): sqlfluff-lint covers transform/tests/ (was
     models only). sqlfluff fix applied LT09, LT02, CP02 to the three
     singular tests; RF04 renamed alias mapping to specialty_map. CP01
     mutation proved the hook fails on a test file. CI runs no lint; that
     belongs to plan S50. Convention: column names lowercase and unquoted,
     CMS's included; DuckDB resolves them regardless of case, and Snowflake
     folds unquoted names to upper case anyway.

Gotcha: DuckDB's SSO credential provider reads the cached SSO token but
     does not refresh it. Once the token goes stale, dbt pauses at
     connection, then fails at the first S3 read with HTTP 403 "No
     credentials are provided" (validation: none defers the check). One AWS
     CLI call with the profile (aws sts get-caller-identity --profile
     pah-admin) refreshes the cache; aws sso login is needed only when the
     login session itself has expired. Applies to any long-running local
     process that reads S3 through DuckDB (Dagster dev, ingest/core/duck.py).
Did: plan S25, staging part one. stg_cms__part_d_claims and
     stg_nppes__providers, views under models/staging/<system>/. dbt_utils
     1.4.1 via a packages.yml range plus package-lock.yml (the pyproject
     plus uv.lock model, ADR-009). 21 model tests; 61 dbt data tests in
     total. Commit efddd8c.
Recon: CMS 12 releases, 2013 to 2024, one batch and one dataset UUID each;
     _extracted_at and _ingested_at constant within a batch. Rows grow
     from 25 (2013) to 2,076 (2024). Grain (npi, brand, generic, year)
     unique at 10,871; (npi, brand, year) is unique too, so generic is
     redundant today but kept as CMS's documented grain. Every CMS column
     is text: no nulls, no non-numeric values, no decimal point in
     whole-number columns, decimal scale within 2, volumes never blank,
     minimum Tot_Clms 11. GE65 flags blank exactly the values they cover.
Verified: staging claims 398,062, equal to the S24 CMS total. Each typed
     count equals rows minus recon blanks (beneficiaries 694, GE65 claims
     8,551, GE65 beneficiaries 61). NPPES: 2,239 rows, 2,220 found, 0
     failed, 1,362 certification dates; earliest enumeration 2005-05-23,
     the first day NPIs were issued.
Mutations: CMS grain, inverted GE65 expression (10,871) and
     accepted_range at 12 fail together, exactly 3. NPPES taxonomy
     not_null fails with 19 (the misses) without its where filter.
Decided: staging is where the append-only landing becomes current state,
     a consequence of ADR-020. CMS: the latest batch of each release year
     wins whole, because a release is a full snapshot and per-row latest
     would keep rows a restatement removed. NPPES: latest successful
     lookup per NPI; a failure never displaces a hit or a miss. Blank
     strings become null except in grain columns. Casts are strict:
     nullif only where CMS documents suppression, so an unexpected blank
     fails loudly. total_claims >= 11 is tested because CMS excludes rows
     built from fewer than 11 claims.
Brief change: Phase 4's CMS load must replace a whole release year, not
     MERGE row by row, or Snowflake keeps rows a restatement removed and
     the two targets disagree. ADR-021 at the end of S26.
Plan changes: dbt_utils pulled forward from S35. Accessories leave in the
     intermediate layer (S28), not staging; docs/sources.md updated.
     _nppes_raw_response stays in landing. ST06 predicted, did not fire;
     .sqlfluff unchanged.
Proof gap: both dedup rules are no-ops on today's data (one batch per
     unit) and cannot fail. S26 adds dbt unit tests with crafted
     restatements; scope addition, justified by ADR-010.
Finding: CMS suppresses Tot_Benes on 10,177 of 10,871 rows (93.6%) across
     all years. The Databricks build's 88.1% was 2024 alone. S36's band
     test needs per-year shares.
Hypothesis, check at S28: nebulized and infused prostacyclins are largely
     billed under Part B (DME), so Part D mostly sees oral and dry-powder
     products, and row growth tracks Orenitram (2014), Uptravi (2016) and
     Tyvaso DPI (2022). If true, Part D's route mix reflects benefit
     design as well as prescribing, which research question one must say.
Candidate: a credential_process profile, so DuckDB calls aws configure
     export-credentials and the CLI refreshes the SSO token itself. Test in
     a housekeeping slot.
Open: S28, the longest-prefix matcher question, unchanged.
Next: plan S26, staging part two. stg_app__patients (latest updated_at per
      patient_id) and stg_app__patient_events (one row per event_id). Then
      dbt unit tests for all four rules with crafted restatements, with up
      to 15 minutes to confirm a source with external_location can be
      mocked. Then ADR-021.

## S26 - 2026-11-23
Did: plan S26, staging part two. stg_app__patients and
     stg_app__patient_events under models/staging/app/; dbt unit tests for
     all four current-state rules; ADR-021. 23 data tests on the new models
     (84 in total) and 4 unit tests. Commit 60c0cb9, rebased over an online
     edit. Staging is complete for all four sources.
Recon: 5,000 patients, index dates 2019-01-01 to 2023-06-30, none updated
     since load. Routes 3,459 oral, 1,385 inhaled, 156 parenteral; copay,
     age and sex match the S17 weights. Every prescriber is in CMS; 16
     patients' prescribers are NPPES misses. 77,192 events: 73,465 fills at
     exactly 30 days and 3,727 discontinuations with null days_supply. No
     orphans; no event before its index date in UTC.
Finding: 1,273 of 5,000 patients censored (25.5%), below the 30 to 45% the
     S17 check aimed for. By route: oral 26.7%, inhaled 21.5%, parenteral
     34.0%, ordered as the designed hazards predict. More events, not
     fewer, so no threat to the Cox fit; noted so S46 is not surprised.
Finding: DuckDB's session time zone is the machine's (America/New_York). A
     plain date cast put 5,003 events before their index date: all 5,000
     first fills (midnight UTC on the index date) plus 3 discontinuations
     on the index date itself, so 3 patients have zero follow-up. In UTC:
     0 before index.
Decided: unit tests use format: sql fixtures. The dict format needs dbt to
     read each input's column types from the warehouse, and the landing
     sources are S3 paths, not catalog tables. SQL fixtures carry their own
     types and run unchanged on Snowflake. Unit tests read no S3, so they
     are the first dbt tests that can run in CI without AWS credentials
     (S50).
Mutations: one sed per model breaking each rule; 4 of 4 unit tests failed
     with the predicted diffs (CMS 25 to 20 plus the dropped 2022 row;
     NPPES hit replaced by the timeout; patients 3 to 2 and 4 to 2; event
     10 twice). Restored, 4 pass. The events case confirms dbt's comparison
     catches duplicated rows.
ADR-021: staging resolves the append-only landing to current state, one
     rule per source. CMS on Snowflake loads by replacing a release year,
     not MERGE; the other MERGEs carry their rule. Closes the S25 proof
     gap and records the brief change.
Accepted: Postgres hard deletes are not captured (no deleted flag).
Open, S27: pin DuckDB's TimeZone to UTC in profiles.yml, so dates do not
     depend on the machine. Phase 4: the Snowflake service user needs
     TIMEZONE = 'UTC' for the same reason (Snowflake's default is
     America/Los_Angeles).
Open, S34 and S46: the 3 zero-follow-up patients (check how lifelines
     treats a duration of 0). The 16 patients whose prescriber NPPES did
     not find: mart_survival_cohort must code their specialty the way
     generate.py did, or coefficient recovery at S46 is biased.
Next: plan S27. Block 0: the UTC decision. Then the luhn_check() macro and
      its test with known valid and invalid NPIs.

## S27 - 2026-11-23
Did: plan S27. DuckDB pinned to UTC; luhn_check() macro; known-answer
     singular test; valid_npi generic test (severity warn) on the three NPI
     columns; .sqlfluffignore. 88 data tests, 4 unit tests. Commit
     6c9373a.
UTC: profiles.yml settings, TimeZone UTC. The S26 plain-cast query went
     from 5,003 events before their index date to 0. Phase 4: the Snowflake
     service user needs TIMEZONE = 'UTC' (Snowflake's default is
     America/Los_Angeles).
Decided: luhn_check is portable as written (substr, try_cast, translate,
     %), so no adapter dispatch. Dispatch waits for S33, where UTC date
     conversion genuinely diverges (timezone() against convert_timezone()).
     try_cast because engines may evaluate the arithmetic before the shape
     checks; the result is never null and never an error.
Decided: validation is layered. valid_npi warns in staging, so an invalid
     NPI is reported on every build without stopping it; S29's
     int_claims__npi_validated flags the row rather than dropping it.
Tested: dbt unit tests target models only, so the macro is tested by a
     singular test over 14 known NPIs: CMS's worked example 1234567893,
     hand-computed check digits including 0, and nine ways to be wrong. It
     reads no data and needs no AWS credentials.
Verified: 0 invalid NPIs among 2,239 CMS prescribers, 2,239 NPPES lookups
     and 1,089 patient prescribers.
Mutations: "subtract 9" changed to "subtract 8". The known-answer test
     failed with exactly the 4 predicted rows: three valid NPIs rejected,
     and 1234567890 accepted. valid_npi warned on 9,848 CMS rows, 2,028
     NPPES NPIs and 4,512 patients, about 90.5% each rather than the 94%
     predicted: NPIs are issued in number ranges, so their digits are not
     evenly spread.
Gotcha: the sqlfluff AL05 autofix removed an "unused" VALUES alias together
     with its column list, renaming the columns col0 to col2; the test
     errored until the columns were read through the alias. Also, a SQL
     comment beginning with the word sqlfluff is parsed as an inline config
     directive.
Gotcha: a bare sqlfluff fix walks the whole repo, .venv included.
     .sqlfluffignore now limits bare runs to transform/models and
     transform/tests, the same scope as the pre-commit hook.
Queued: credential_process profile, for a housekeeping slot.
Next: plan S28, route resolution: int_drugs__route_resolved, and whether
      ADR-002's longest-prefix matcher survives now that route lives in the
      vocabulary at pair grain and pair coverage is tested both ways.

## S28 - 2026-11-24
Did: plan S28, route resolution. int_drugs__route_resolved (ephemeral): one
     row per (generic, brand) pair with molecule, route and product type
     from an exact left join to drug_vocabulary. Tests: unique pair,
     not_null on the three attributes, route resolution keeps every claim
     row, drugs resolve to their own vocabulary row. ADR-022. 94 data
     tests, 4 unit tests. Commits 12a775e and d0090ec.
Decided: ADR-002's longest-prefix matcher is retired in the port (ADR-022,
     amends the spec). The vocabulary holds the exact stored pairs and
     ingest refuses unknown ones, so a fallback could never fire; if it
     did, it would guess.
Recon: 12 pairs cover all 10,871 rows and 398,062 claims. Veletri appears
     under two generic strings (Arginine to 2019, plain from 2020); generic
     injections carry the brand names Treprostinil and Epoprostenol Sodium;
     Treprostinil/Neb Accessories is Tyvaso (drug, 2013 to 2015) and Tyvaso
     Refill Kit (accessory, 2016 to 2024). 2024 has exactly 450 Orenitram Er
     rows, ADR-002's figure, but the Databricks build's 1,603 rows match no
     single year here, so its filter differed. Open for the write-up.
Mutation: join on the brand's first word, ADR-002's mistake mirrored.
     Dropped 4,985 rows (Orenitram Er 3,777, Tyvaso Dpi 1,206, Epoprostenol
     Sodium 2): not_null failed on 3 pairs, row count 5,886 of 10,871. I
     predicted 4 pairs and 5,064 rows; the gap is the finding. Tyvaso
     Refill Kit matched the Tyvaso drug row and became an inhaled drug, 79
     rows and 1,028 claims, with every count still adding up. The own-row
     test was added for that case; under the same mutation it fails with 4
     rows, the Refill Kit among them.
Finding: Part D's route mix follows benefit design. Nebulised Tyvaso is in
     Part D only 2013 to 2015, inhaled is near zero 2016 to 2021, and Tyvaso
     DPI brings it to 33% of 2024 drug claims. Oral growth follows Orenitram
     (2014) and Uptravi (2016). Recorded in docs/sources.md (Route), with the
     PH Association's Part B and Part D coverage list. Closes the S25
     hypothesis.
Finding: counting Tyvaso Refill Kit as inhaled, as the Databricks mapping
     did, would make it nearly the whole inhaled series in 2016 to 2021
     (2017: 65 kit claims against 12 drug claims).
Next: plan S29, int_claims__npi_validated (carrying the Luhn result as a
      flag) and int_providers__specialty_grouped.

## S29 - 2026-11-24
Did: plan S29, the remaining intermediates. int_claims__npi_validated:
     every staged claim row plus is_npi_valid (luhn_check), flagged and
     never dropped, held to staging by dbt_utils.equal_rowcount.
     int_providers__specialty_grouped: one row per CMS prescriber, driven
     from the claims, with nppes_found, taxonomy, specialty_category (an
     explicit 'unknown' for NPPES misses) and is_pulmonary_disease. 103
     data tests, 4 unit tests. Commit b2f6720. All three intermediates in
     the spec are built.
Finding: "pulmonology" meant two things. RQ1's category holds 1,208
     providers (207RP1001X 1,043, critical care 154, sleep 10, anesthesiology
     critical care 1). generate.py's ground truth used a description
     containing "pulmonary", which is 207RP1001X alone. Using the category
     as RQ2's covariate would have miscoded 88 prescribers and 420 patients
     (8.4%) and biased the S46 coefficient toward zero. RQ2 uses
     is_pulmonary_disease (code 207RP1001X), and a singular test holds it to
     the generator's rule. Closes the S26 open item: NPPES misses are false
     under both rules.
Finding: the cohort's 1,089 prescribers all come from the 2023 release
     (1,100); 5,000 draws from 1,100 give about 1,088 distinct. The
     generator ran when only 2023 had landed, on the same cached NPPES
     lookups staging reads now. Recorded in docs/sources.md.
Verified: the specialty totals reproduce S24's reconciliation exactly,
     now with unknown as its own row (19 providers, 2,593 claims); 398,062
     claims in total. All 10,871 claim rows have a valid NPI.
Mutations: removing 207RP1001X from the seed and moving the covariate to
     207RC0200X failed exactly 3 tests: not_null on specialty_category
     (1,043), the S24 coverage test (1) and the generator-rule test (1,197,
     which is 1,043 plus 154). Dropping 2013 from the claims model failed
     equal_rowcount with 25. All as predicted.
Next: plan S30, snap_provider, the SCD2 snapshot on specialty and
      location: check strategy, grain, source model, and what "provider as
      at claim date" can mean when NPPES history starts at the first lookup
      in 2026, years after the 2013 to 2024 claims.

## S30 - 2026-11-24
Did: plan S30, the provider history. int_providers__history derives SCD2
     from every successful NPPES lookup in the landing zone instead of a
     dbt snapshot. Tracks nppes_found, taxonomy_code, location_state and
     location_postal_code; a version starts wherever one differs from the
     previous observation; failed lookups are ignored, cache re-landings
     collapse, a miss is a version. Materialised as a table. Two singular
     tests (one current version per NPI; the current version matches
     staging), mutually_exclusive_ranges with no gaps, and the first
     intermediate unit test (five NPIs, four batches). 110 data tests, 5
     unit tests. Commit 9acf3b8.
Decided: ADR-023. Reverses the S14 decision to build the SCD2 from CMS
     attributes, which the S30 plan missed and the S30 close caught: S29
     made the NPPES taxonomy the specialty, and CMS's per-year values
     already arrive on the claim row. Amends the spec's snap_provider and
     ADR-021's NPPES MERGE: Phase 4 keeps every NPPES batch. Snapshot
     config and transform/snapshots/ removed.
Recon: one NPPES batch, 2,239 lookups fetched 2026-11-08 to 2026-11-11, no
     failures. The history starts 8 November; I predicted about 6
     November. Every fact row predates it (claims 2013 to 2024, patient
     events 2019 to 2023), so every one joins to the earliest version,
     flagged. How wrong that can be: of 2,220 found prescribers, 87 (3.9%)
     have a different state in their last CMS year than in NPPES today; of
     1,544 multi-year prescribers, 103 (6.7%) changed state and 236 (15.3%)
     changed CMS prescriber type within CMS's own years (an upper bound;
     the label is noisy).
Lint: sqlfluff's duckdb dialect read the FROM of `is distinct from` in a
     select-list case as the start of the FROM clause, so it parsed the
     rest as unparsable and reported with_previous as unused. DuckDB ran
     the model fine. Parenthesising each comparison fixes the parse; the
     same comparison in a WHERE clause parses as written.
Mutations: counting failed lookups failed the unit test (1000000002 split
     into three versions). Emptying the history failed only the staging
     cross-check, 2,239 rows; the other six data tests pass on an empty
     table. Ignoring taxonomy changes did not run the first time: the
     parentheses changed the line sed was looking for, sed matched nothing
     and exited 0, and the unit test failed on the other mutation, which
     hid the miss. Rerun alone behind a diff check, it collapsed
     1000000001 to one version of four observations, as predicted.
Lesson: one mutation per test run, and `git diff --stat` before the tests.
     A sed that matches nothing still succeeds.
Next: plan S31, dim_provider (versions from int_providers__history, a
      backfill flag for facts before a provider's first observation,
      specialty category per version), dim_drug, dim_date.

## S31 - 2026-11-26
Did: plan S31, the dimensions. dim_provider: one row per version of
     int_providers__history, with specialty_category and
     is_pulmonary_disease resolved per version, and two ranges: observed
     (valid_from, valid_to) and effective (what facts join on), where the
     first version reaches back to 1900 and the current one forward to
     9999. dim_drug: one row per (generic, brand) pair, 12 rows. dim_date:
     one row per day, 2013 to 2026, 5,113 rows. Surrogate keys from
     dbt_utils. Three singular tests and a unit test (two NPIs, five
     versions). 133 data tests, 6 unit tests. Commit 6e8566f.
Decided: the backfill flag belongs to the facts. The dimension carries
     both ranges, and a fact dated before its version's valid_from has
     joined a backfilled version (S32, S33). This implements ADR-023's
     "flagged as backfilled"; it does not change it.
Design calls: the specialty rule now lives in dim_provider (per version)
     and int_providers__specialty_grouped (current lookup);
     assert_dim_provider_current_matches_specialty_grouped holds the two to
     one answer and checks that every CMS prescriber has a current version.
     Whether S34's aggregate reads dim_provider, retiring the intermediate,
     is open. dim_date's range is fixed rather than derived, and
     assert_dim_date_covers_every_fact_date catches a fact outside it; its
     attributes use extract() and case only, leaving out day of week and
     ISO week, which DuckDB and Snowflake spell differently.
Verified: current versions reproduce S29's specialty counts (pulmonology
     1,208, of which 1,043 pulmonary disease; cardiology 501; advanced
     practice 380; primary care 67; unspecified 30; unknown 19; pediatrics
     18; other 16). With one NPPES batch every version spans all time.
     dim_drug: 2 oral, 4 inhaled, 6 parenteral, 1 accessory. Every fact
     date (claims 2013 to 2024, patients and events 2019 to 2023) is in
     dim_date.
Finding: dim_drug has 12 rows where the Databricks build had 8 drugs. The
     grain moved from normalised brand to stored pair (ADR-022). For the
     migration write-up.
Mutations: each run alone behind git diff --stat. A first version that
     does not reach back failed cover-all-time (2,239) and the unit test
     (both first versions); mutually_exclusive_ranges passed, since the
     ranges still meet end to end. The covariate moved to 207RC0200X failed
     the cross-check (1,197, S29's 1,043 plus 154) and the unit test (all
     three versions of 1000000001). dim_date from 2014 failed the coverage
     test (2: 2013-01-01 and 2013-12-31). drug_key from brand alone failed
     unique (1: Veletri). All as predicted.
Tooling: the S31 commit was the first to stage more than four lintable
     SQL files (six; three was the most before). pre-commit split the
     sqlfluff hook into two parallel processes, both dbt templaters opened
     data/warehouse.duckdb, and DuckDB allows one writer, so one failed on
     the file lock. require_serial: true on the hook keeps it to one
     process, which also compiles the project once instead of twice.
Next: plan S32, fct_claims: incremental with merge on the claim's natural
      key and a lookback window, provider_key and drug_key, CMS's per-year
      prescriber type and state (ADR-023), the backfill flag, and which
      date a data year joins on.

## S32 - 2026-11-26
Did: plan S32, the claims fact. fct_claims: incremental, delete+insert on
     data_year, loading a release year only when staging holds a batch for
     it that the fact has not loaded (ADR-024); the provider version in
     effect on data_year_end, the last day of the data year; the drug by
     exact pair; CMS's type and state for the year kept; _loaded_at from
     run_started_at. assert_fct_claims_matches_staging compares the fact
     with staging on grain, batch and row hash. Two unit tests: the as-at
     join, and which years an incremental run loads. 147 data tests, 8
     unit tests. Commit c0db1ad.
Decided: ADR-024. Amends the spec's merge and lookback window: a merge
     keeps a row a restatement dropped (ADR-021's reason, applied to the
     fact), and comparing batch ids is exact where a lookback estimates.
     S33's events are where a merge and a lookback fit.
Recon: one batch per year, 2013 to 2024. Rows grow from 25 (344 claims)
     in 2013 to 2,076 (84,146) in 2024; 2022 has more rows than 2021 but
     fewer claims (44,486 against 46,700).
Verified: 10,871 rows and keys, 398,062 claims, 12 years, 12 batches,
     2,239 providers, 12 drugs, every row backfilled, 0 invalid NPIs,
     10,177 suppressed beneficiary counts, one _loaded_at.
Drill: a rerun loaded nothing. 2019 faked as restated (981 rows on a
     superseded batch plus one row the release no longer has) failed the
     staging check with 982; the next run replaced 2019 whole and the
     check passed, with only 2019 reloaded.
Mutations: each alone behind git diff --stat. As at the first day of the
     year: the as-at unit test failed (2019 backfilled, 2020 on the
     earlier version), and no data test can see it. Incremental filter
     dropped: the other unit test failed (2018 and 2019 came through). The
     spec's merge against the same restatement: the staging check failed
     with 1, the dropped row kept; a delete+insert run afterwards left it,
     since the merge had already rewritten 2019's batch ids, and only
     --full-refresh removed it. All as predicted.
Next: plan S33, fct_patient_events: incremental on events, which do
      arrive late; ADR-018's watermark-on-arrival point decides what the
      lookback reads.

## S33 - 2026-11-30
Did: plan S33, the events fact. fct_patient_events: incremental, loading
     the staged events whose event_id the fact does not hold (ADR-025),
     merge on event_id; the version of the patient's prescriber in effect
     at event_timestamp, on half-open ranges; event_date as the UTC date;
     created_at kept (ADR-018). assert_fct_patient_events_matches_staging
     compares event ids and content hashes. Two unit tests: the as-at join
     (a version boundary and a UTC date), and which events an incremental
     run loads. 159 data tests, 10 unit tests. Commit bd503e5.
Decided: ADR-025. Amends plan S33's "incremental on event timestamp", the
     spec's lookback window and ADR-024's expectation that it fits here:
     events are append-only, so what is new is what is missing, an exact
     comparison with no clock. Neither fact has a lookback window. Notes
     on ADR-018 and ADR-024 point to it.
Recon: 77,192 events in one batch from 5,000 patients, 2019-01-01 to
     2023-12-30; 73,465 fills and 3,727 discontinuations, so 1,273
     patients are censored. Their prescribers are 1,089 of the 1,100 NPIs
     in the 2023 release.
Verified: every event once, every one backfilled, one load time after the
     first build.
Drill: a rerun loaded nothing. The 345 events of 1 to 7 March 2021,
     removed from the fact as if they had landed after its last load,
     failed the staging check with 345; the next run loaded those 345 and
     nothing else.
Mutations: each alone behind git diff --stat. Filter dropped: the
     incremental unit test failed (events 1 to 3 came through). Ranges
     closed at the end: the as-at unit test failed (event 3, on the
     boundary, joined both versions). The plan's event_timestamp watermark
     with a three-day lookback, against the same week: a green run that
     reloaded 10 events from 28 to 30 December 2023 and left the 345 out;
     the staging check failed with 345, and the restored rule loaded them
     on the next run without a full refresh. All as predicted.
Next: plan S34, agg_specialty_route_share (accessories out, product_type
      'drug') and mart_survival_cohort; whether the aggregate reads
      dim_provider and retires int_providers__specialty_grouped (open
      since S31).

## S34 - 2026-12-01
Did: plan S34, the two research marts. agg_specialty_route_share: drug
     claims by specialty category, route and data year, read through
     fct_claims to dim_provider (specialty as at the end of the data year)
     and dim_drug (accessories out); claims, rows, prescribers, drug cost,
     suppressed and backfilled row counts, and two shares that do not add
     up. mart_survival_cohort: one row per patient, with covariates, the
     prescriber as at index_date, is_discontinued, and duration_days to
     the discontinuation or to the study end (var survival_study_end,
     2023-12-31, generate.py's STUDY_END). Tests: reconciliation to
     fct_claims by year, shares summing to one, follow-up matching fills,
     one discontinuation per patient, and a unit test for the cohort. 182
     data tests, 11 unit tests. Commits da6bfd6 and a2f6ae5.
Decided: the aggregate reads the facts and dimensions, so
     int_providers__specialty_grouped has nothing left to do; it retires
     at S35. Beneficiary counts are not aggregated (10,098 of 10,792 drug
     rows suppressed); the spec's suppression_adjusted_benes macro is a
     decision for S36. Models use no aggregate FILTER clause, which
     Snowflake lacks.
Recon: 397,034 drug claims on 10,792 rows; the 79 accessory rows (1,028
     claims) all have beneficiaries suppressed. 168 cells over 92
     specialty years. Drug-only totals: pulmonology 216,319, cardiology
     110,944, advanced practice 49,462, unspecified 6,558, primary care
     6,520, other 2,743, unknown 2,593, pediatrics 1,895. Cohort: 5,000
     patients, 3,727 discontinued, 1,273 censored, 3 with zero duration;
     durations run from 0 to 1,818 days, at least 184 when censored.
     2,387 patients (47.7%) have a pulmonary-disease prescriber.
Verified: route totals match S28's table exactly (oral 345,547, inhaled
     46,092, parenteral 5,395); fills (73,465) and prescribers (1,089)
     match S33.
Mutations: accessories counted as drugs: the reconciliation failed for 9
     years, 2016 to 2024. Route share over the whole year: the shares
     test failed with 92, every specialty year. Prescriber as of today:
     the unit test failed (patient 1 moved to p2 and lost the covariate).
     A second discontinuation: the one-per-patient test failed with 1.
     Censoring a day early did not run the first time (see Incident);
     rerun, the fills test failed with 47, the censored patients on a
     30-day boundary. All as predicted.
Incident: the cohort's YAML block was appended twice, pasted again after
     the terminal display garbled (246 lines became 286; the commit had
     447 insertions, not 407). Partial parsing hid the duplicate until
     the censoring mutation's --vars forced a full parse, which failed to
     compile, so that mutation never ran and its passing tests read the
     unchanged table. Fixed in a2f6ae5.
Lesson: an append (cat >>) is not idempotent; check wc -l before pasting
     a block again. Commit blocks now run dbt parse --no-partial-parse
     first.
Next: plan S35: retire int_providers__specialty_grouped (the
      generator-rule test moves to dim_provider, and the cross-check goes
      with it), then the layer reconciliation the plan names.

## S35 - 2026-12-01
Did: plan S35. Retired int_providers__specialty_grouped: the
     generator-rule test now reads dim_provider's current versions against
     stg_nppes__providers' taxonomy description, and the S31 cross-check
     went with the model. Every prescriber in use still needs a version,
     through the provider_key relationships tests on both facts and the
     cohort (commit 0ca4e44). Added the layer reconciliation the plan
     names: assert_staging_reconciles_to_landing, one count per source
     with CMS counted against the batches staging chose, and equal_rowcount
     from dim_provider to int_providers__history and from dim_drug to
     int_drugs__route_resolved (commit 7dc9c43). 14 models, 178 data
     tests, 11 unit tests; the whole project builds in about nine seconds,
     203 nodes.
Reconciliation map, landing to marts:
     landing to staging: assert_staging_reconciles_to_landing (S35).
     staging to intermediate: int_claims equal_rowcount (S29), route
     resolution keeps every claim row (S28), history current matches
     staging (S30).
     intermediate to dimensions: the two equal_rowcounts (S35).
     staging to facts: both facts match staging row for row (S32, S33).
     facts to marts: the aggregate reconciles to fct_claims by year, the
     cohort's rows equal the patients', and its follow-up matches the
     fills (S34).
Recon: each source has landed once: CMS 10,871 rows in 12 batches, NPPES
     2,239, patients 5,000 and events 77,192. Staging's dedup rules
     therefore choose nothing on real data; only S26's unit tests
     exercise them.
Mutations: the covariate moved to critical care (207RC0200X) failed the
     repointed generator test with 1,197 rows. Staging keeping each
     patient's second landing failed the landing reconciliation with 1
     row (patients: 5,000 landed, 0 staged). All as predicted.
Schedule: on plan; the slip contingency (pruning) was not needed.
Next: plan S36, advanced tests: the CMS suppression-rate band, the
      suppression_adjusted_benes decision (S34), and dbt_expectations for
      distribution drift.

## S36 - 2026-12-01
Did: plan S36, advanced tests. Three CMS domain tests (commit efe000e):
     assert_cms_suppression_rate_within_band, every data year at least 80%
     suppressed and, from 135 rows, below 100%;
     assert_cms_brands_match_us_launch_years, no rows before a brand's US
     launch and the two oral brands present in every year since; and a
     reported beneficiary count at least 11 and never above the claims.
     dbt_expectations 0.10.10 (Metaplane's; calogica's stops at 0.10.4)
     with dbt_date 0.21.0, and six expression_between z-tests holding the
     cohort's covariate shares within four standard errors of
     generate.py's weights (commit 4fd20ad). 14 models, 188 data tests,
     11 unit tests; the build is 213 nodes in about eleven seconds.
Recon: suppression runs from 90.2% (2024) to 97.5% (2015, 2016) in every
     year from 2014. The smallest reported count is exactly 11 in every
     year from 2015, the CMS threshold showing in the data, and
     beneficiaries never exceed claims. The cohort's shares sit within
     1.11 standard errors of the weights.
Correction: my band said no year is fully suppressed. 2013 is: its 25
     rows predate the oral products, and a 95% rate suppresses every row
     of a year that size about one time in four. The upper bound now
     applies from 135 rows, where chance falls under 1 in 1,000
     (0.95 ^ rows < 0.001). The recon STOP caught it before the test was
     committed.
Finding: generic treprostinil reaches Part D in 2021, two years after its
     2019 launch; infusion is covered mostly under Part B.
Finding: beneficiaries across the drug rows lie between 21,525 and
     112,407, and a midpoint would make 82.9% of any total imputed.
     ADR-026: no suppression_adjusted_benes; beneficiaries stay at row
     grain, measured in claims instead.
Mutations: suppression read with IS NULL failed the band with 12, every
     year at 0%. Every release mapped a year early failed the launch test
     with 3 (Orenitram Er 2013, Uptravi 2015, Tyvaso Dpi 2021); generic
     treprostinil's first rows, 2021, stay after its launch. Inhaled
     folded into parenteral failed both route tests, copay tiers 2 to 4
     rotated failed all three tier tests, and 75+ folded into 65 to 74
     failed the age test. All as predicted once recon was in.
Declined: ADR-017's requested == found + missed + failed holds by
     construction, since the manifest counts the rows it lands; amended.
     ADR-015's row-count band became the launch years and the oral floor;
     amended. A moving-stdev drift test on CMS: twelve annual points with a
     step at each launch would either flap or test nothing.
Process: pre-commit stashes unstaged changes, packages.yml and its lock
     included, and the dbt templater then refuses to compile against the
     installed packages. Commit a package change first, or alone.
Next: plan S37, docs and gate G3: a description on every model and
      column, exposures for Streamlit, Power BI and the survival notebook,
      dbt docs generate.

## S37 - 2026-12-01
Did: plan S37, docs and gate G3. Every model and column described: 61
     shared docs blocks in transform/models/_docs.md (provenance, the CMS
     volumes, provider and patient attributes) referenced from all five
     models files, an overview page for the docs site, and the three
     project macros (commit 0bac289). Exposures for the Streamlit app, the
     survival model and the Power BI report, declared before they are
     built and marked planned. scripts/check_dbt_docs.py reads
     manifest.json and catalog.json and fails on a missing description or
     on a documented column the model no longer produces (commit
     dfa3b3d). Tests unchanged: 188 data, 11 unit.
GATE G3 passed: dbt build PASS=213, plus 3 exposure no-ops, in 8.9
     seconds; dbt docs generate wrote the catalog; the three exposures
     resolve, with 9 models upstream of Power BI; the coverage check reads
     16 models and seeds, 258 columns, 0 problems. The modeling bullet is
     true now, except "published", which waits for hosted docs at S51.
Baseline: before S37 the same check found 170 of 221 checkable columns
     undocumented. Every model already had a description; the YAML listed
     only the columns that carried tests.
Mutations: a deleted description failed the check with 1; a documented
     column renamed failed it with 2 (documented but not produced, and
     the real column undocumented); an exposure ref to dim_dates failed
     the parse.
Delivery: the Windows download was not found, so the archive came over
     as pasted base64; its checksum matched.
Fixed: the exposures' owner is Libert Kanojerera, the legal name, as in
     pyproject.toml; LibertyKanojerera is the GitHub handle.
Not covered, by design: the sources' raw landing columns
     (docs/sources.md) and the singular tests, whose SQL comments
     describe them.
Next: plan S38, Dagster scaffold: definitions.py, resources for DuckDB
      and S3, dagster dev runs. Phase 3 begins.

## S38 - 2026-12-02
Did: plan S38, Dagster scaffold. dagster 1.13.31, dagster-webserver
     1.13.31 and dagster-dbt 0.29.31 resolved against the existing lock:
     53 packages added, none of the existing 124 moved (commit 9f56b79).
     orchestrate/definitions.py loads from [tool.dagster] as code location
     pah, with three resources and no assets: AwsSessionResource,
     environment keys first and the SSO profile otherwise, a session per
     call; WarehouseResource, data/warehouse.duckdb read-only by default
     with icu, httpfs, aws, UTC and an S3 secret; LandingBucketResource,
     committed batches by manifest. mypy now covers orchestrate/. Seven
     unit tests and two integration tests (commit 00ac893). ADR-027.
Checked: pytest 75 passed, 32 deselected. dagster definitions validate
     passed. dagster dev served on 3000, the UI and GraphQL listed aws,
     landing and warehouse, versions 1.13.31. Live through the resources:
     12 committed CMS batches, 1 NPPES batch, 10,871 rows read from
     stg_cms__part_d_claims over S3.
Probe: a read-only connection held through the resource made dbt debug
     fail with "Could not set lock on file"; after release it passed. A
     reader and dbt cannot overlap; S40 must serialise them.
Finding: dagster-duckdb's DuckDBResource opens read-write on every
     connection and retries the lock, and has no S3 secret; botocore
     drops environment keys when given an explicit profile. Both reasons
     for ADR-027.
Finding: the shell exported AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY,
     AWS_SESSION_TOKEN and AWS_CREDENTIAL_EXPIRATION, already expired.
     With the expiration set, botocore refuses the keys ("refreshed
     credentials are still expired"), which failed four unit tests whose
     fixture had not cleared it; it does now. Environment first would
     also have picked those keys over the SSO profile, for Dagster and
     for dbt. Block 0's aws sts call cannot see it, since --profile
     overrides the environment. Unset; Block 0 now warns on static keys.
Mutations: credential order flipped failed 5 (both credential tests and
     the three warehouse tests, whose profile does not exist in the
     isolated config; I predicted 2, having run only the non-warehouse
     tests in the sandbox). Read-write default failed the read-only test,
     a manifest-free batch regex failed the batch test (aaa listed twice,
     bbb uncommitted), New York time failed the UTC test, a wrong secret
     key failed the live staging read, and landing_test as the root
     failed the live batch count.
Plan errors: Block 1 had no git add, so its first commit had nothing
     staged; Block 0 exported DAGSTER_HOME without creating it; the test
     fixture above. The push after Block 1 met a README commit made
     overnight (6a5962c) and was rebased onto it.
Notes: uv.lock's format revision went from 3 to 5 with the local uv,
     which is the extra deleted line in the lock diff. dagster dev prints
     a SupersessionWarning for dg dev; dg changes the project layout and
     belongs to ADR-008 (S65). build_resources raises a DeprecationWarning
     from inside Dagster (InitResourceContext.dagster_run); harmless.
     Venv black (26.x) and the hook's black (24.4.2) disagree; let the
     hook format until Black target-version is settled.
Next: plan S39, extractor assets: one @asset per source wrapping the
      existing CLI logic, using the landing resource; check the source of
      the exported AWS keys first.

## S39 - 2026-12-03
Did: plan S39, extractor assets. Four assets keyed ["landing", <table>],
     the keys dagster-dbt gives the dbt source tables: landing/cms_part_d,
     landing/nppes (downstream of CMS), landing/app_postgres_patients and
     landing/app_postgres_patient_events. They call the ingest source
     functions as the CLI does; nothing in ingest/ changed.
     IngestStateResource stamps the run log with the Dagster run id and
     triggered_by dagster; LandingBucketResource.writer() gives the ingest
     writer its S3 client. Steps run in process. Six unit tests (commit
     2cfcba1). ADR-028.
Checked: pytest 81 passed, 32 deselected; dagster asset list showed the
     four keys; definitions validate passed.
Live: one run materialised all four, NPPES after CMS, RUN_SUCCESS.
     ingestion_log went from 15 to 19 rows, all four from one run id with
     triggered_by dagster: CMS, patients and events no_new_rows, NPPES
     success with 2,239 rows. Checkpoints unchanged (cms_part_d 2024). The
     lineage view shows NPPES downstream of CMS, kinds on every asset.
Finding: the first repeat NPPES batch. dbt build passed 213 over two
     batches, and int_providers__history kept 2,239 versions with 2,239
     observations: every lookup came from the cache with its original
     fetch time and counted once, as ADR-023 says. The first evidence of
     that rule outside its unit test.
Mutations: the CMS key renamed failed the dbt-source key test; the NPPES
     dependency removed failed the dependency test; the run log stamped
     cli failed the CMS and NPPES log tests; status always "landed" failed
     the Postgres test; the CMS call skipped failed the CMS test and the
     failure test. All as predicted.
Changed: two S38 tests. The definitions carry four resources, and the
     live NPPES batch count is a floor, since NPPES lands a batch per run.
Finding: the stale AWS keys at S38 did not come from .bashrc. Its
     withaws() runs the export inside a subshell, which cannot leave
     variables in the calling shell, so they came from an export typed
     into that long-lived shell. withaws() was commented out on a wrong
     reading of mine; restoring it is safe. A new shell showed no keys.
Plan errors: the first base64 block in Block 1 was typed, not copied
     from the tool output, and could not decode. Resent verbatim, the
     checksum matched. Base64 is only ever copied, never written.
Notes: Dagster checks the context annotation at definition time, so
     extract.py cannot use from __future__ import annotations.
     context.run_id is deprecated in 1.13 for context.run.run_id. The
     dagster asset commands need -m; only dagster dev reads [tool.dagster].
Next: plan S40, dbt integration: @dbt_assets with DbtCliResource, the
      staging models attaching to the landing assets by key; serialise
      dbt against the warehouse readers.

## S40 - 2026-12-07
Did: plan S40, dbt as Dagster assets. @dbt_assets over the manifest
     through DbtProject, which re-parses under dagster dev and never runs
     dbt deps. Staging sources resolve to the four extractor assets: 18
     assets, no stubs, groups by layer (landing 4, staging 4,
     intermediate 1, marts 7, seeds 2). 146 dbt tests load as asset
     checks. orchestrate/project.py anchors paths at the repo root; the
     dbt step makes DBT_DUCKDB_PATH absolute for the dbt process only.
     .dagster_home/dagster.yaml is versioned: one run at a time. Eight
     tests (commit 78b4b54). ADR-029.
Checked: pytest 89 passed, 32 deselected; 18 assets; validate passed.
Live: Materialize all from the UI went through the queue and the daemon:
     run 3d272f4b, 18 materialisations, 146 checks passed, dbt build
     PASS=213 under Dagster in 26 seconds of a 75-second run. NPPES landed
     a third batch, all 2,239 from cache; history stayed (2239, 2239,
     2239). A seed-only run (55cb6da3): 1 materialisation, 9 checks.
     ingestion_log 19 to 23. The warehouse was rewritten in place and no
     transform/data appeared.
Finding: dagster-dbt runs dbt from transform/, while the profile's
     warehouse path is relative to the repo root. Without the fix a
     Dagster run would have built a new, empty warehouse under
     transform/data, without an error. Caught in the sandbox first.
Finding: 42 of the 188 dbt tests are not asset checks: 24 source tests
     (enable_source_tests_as_checks fails to load against this project),
     12 singular tests over several models, among them every
     reconciliation test, and 6 tests on the ephemeral models. They are
     not hidden: dagster-dbt logs each as an asset observation with a
     warning. Correction: I said they are skipped when only some assets
     are built. The seed-only run also ran the two vocabulary singular
     tests (11 passes, not 9), because dbt's eager indirect selection
     picks any test with a selected parent. S43 decides how to attach.
Mutations: dbt started without the absolute path, the variable left in
     the Dagster process, every asset in one group, the CMS extractor key
     renamed, a relative path left relative, two runs allowed and asset
     checks switched off: each failed its tests, as predicted.
Not shown: a run held in the queue. The seed run was launched after the
     full run had finished, so nothing waited. The daemon logged
     "Maximum is 1" throughout, so the limit is read; S41 shows a held
     run.
Notes: my run_results prediction left out the 3 exposure no-ops. dbt
     prints "Unable to do partial parsing because profile has changed"
     on every Dagster run, since the absolute path differs from the
     relative one parse used; a full parse costs a few seconds. The
     snowflake connector warns about urllib3 on import; harmless.
Next: plan S41, partitions: daily events, yearly CMS; first, hold one run
      in the queue behind another.

## S41 - 2026-12-09
Did: plan S41, partitions. Asked first, since the plan's "daily on
     patient events" met ADR-018 and ADR-025: events by arrival day,
     CMS by a static list of release years. landing/cms_part_d has 12
     partitions, 2013 to 2024, one year per run; a run lands that year's
     release again from the catalog, as the CLI's --year path does.
     landing/app_postgres_patient_events has daily UTC partitions from
     2019-01-01; a run lands created_at in [start, end) through the new
     ingest function extract_window, with no checkpoint, and any range of
     days is one run. extract_window refuses a window whose end is not
     yet past now() - 1 minute on the database clock. A live test holds
     the years to the CMS catalog (commit 588bca7). ADR-030.
Checked: pytest 95 passed, 37 deselected; the four window tests passed
     against Postgres, in the sandbox (a local Postgres 16 with a seeded
     cohort) and here.
Live: a two-year CMS backfill made two runs; the second showed Queued
     while the first ran, and the daemon held it ("Maximum is 1") until
     the first finished. S40's missing evidence. 2020 landed 1,169 rows
     and 2021 1,202, matching staging. Events 2021-09-11 landed 47 and
     2021-03-02 landed 58, each the count of rows that arrived that day.
     ingestion_log 23 to 28; CMS batches 12 to 14, event batches 1 to 3;
     no checkpoint moved. dbt build passed 213 and staging and both facts
     kept their counts (10,871 and 77,192): re-landed years and days
     resolve to the same rows. The catalog test passed against CMS.
Finding: the first events run failed because the SSO token had expired
     overnight; fetching the Postgres secret raised before any
     connection. The run log has a failed row, nothing landed, and the
     partition showed red until it was run again. A schedule (S44) on
     this machine meets the same wall whenever the SSO session lapses.
Mutations: the window start made exclusive (every arrival sits on
     midnight, so the window came back empty), the closed-window check
     removed, naive bounds allowed, the events partitions a day late, a
     2025 partition, events backfilled a day per run, and the missing
     year's message removed: each failed its tests, as predicted.
Notes: I predicted 2,898 event partitions on Dec 8; the UI showed 2,899
     on Dec 9, one more closed day. backfill_policy is a beta parameter
     in Dagster 1.13 and warns on every load. At 11:13 the code server
     logged "No heartbeat received in 45 seconds" and restarted itself;
     the location reloaded and no run was affected. Runs inside a
     backfill are hidden from the Runs list unless "Show runs within
     backfills" is ticked.
Next: plan S42, a real backfill: every event arrival day in one run and
      the twelve CMS years in twelve, then dbt, with the asset-graph
      screenshot.
