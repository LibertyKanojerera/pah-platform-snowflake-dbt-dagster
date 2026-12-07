# ADR-029: dbt assets from the manifest, absolute warehouse path, one run

Status: Accepted, plan S40
Related: ADR-028 (extractor assets keyed as dbt sources), ADR-027 (Dagster
resources, single writer), ADR-009 (version pinning), ADR-010 (mutation
testing)

## Context

S40 puts the dbt project under Dagster with dagster-dbt 0.29.31. Four
things had to be settled: where the asset definitions come from, which
warehouse file the dbt process opens, what becomes of the 188 dbt tests,
and how a second run is kept off the DuckDB files while one is writing.

dagster-dbt starts dbt with transform/ as its working directory. The dbt
profile names the warehouse relative to the repo root, where every other
dbt command in the project runs, so the same relative path would point
at transform/data/warehouse.duckdb. DuckDB creates a missing file
without complaint.

## Decision

- dbt assets come from the manifest through DbtProject. Under dagster
  dev the code location re-parses on every load; it never runs dbt deps,
  which stays a deliberate step with its own commit (ADR-009). Elsewhere
  transform/target/manifest.json must exist; the commit routine writes
  it.
- Asset keys are dagster-dbt's defaults: the configured schema and the
  model name (staging/stg_cms__part_d_claims, marts/fct_claims).
  int_providers__history has a bare key because its folder sets no
  schema. Sources resolve to the extractor assets by key (ADR-028).
- Groups follow the layers: the folder under models/, or seeds.
- orchestrate/project.py anchors paths at the repo root. The dbt step
  sets DBT_DUCKDB_PATH to the absolute warehouse path while the dbt
  process starts and restores it after, so only that process sees it.
- dbt tests attached to a non-ephemeral model or seed load as asset
  checks: 146. The other 42 stay as they are for now.
- No fetch_row_counts(): it would query the warehouse from the Dagster
  process while dbt holds the write lock.
- .dagster_home/dagster.yaml is versioned, the only tracked file in that
  folder, with concurrency.runs.max_concurrent_runs: 1. Runs from the
  UI, a schedule or a sensor wait their turn; steps within a run already
  go one at a time (ADR-028).

## Evidence

- A run launched from the UI materialised all 18 assets and passed all
  146 checks; dbt reported PASS=213. The repo warehouse was rewritten
  and no transform/data appeared.
- A seed-only run built one asset and passed its nine checks.
- The daemon logged "Maximum is 1" through both runs. No run was held in
  the queue during S40; S41 shows one.
- Mutations: dropping the path fix, leaking the variable, collapsing the
  groups, renaming an extractor key, leaving a relative path relative,
  allowing two runs and switching checks off each failed a test (session
  log, S40).

## Consequences

- 42 dbt tests are not checks: 24 source tests, 12 singular tests over
  several models (every reconciliation test among them) and 6 tests on
  the two ephemeral models. They still run, in full builds and whenever
  dbt's eager indirect selection picks them, and dagster-dbt records each
  as an asset observation with a warning. A failing one should still
  fail the dbt step, since dagster-dbt raises when dbt exits non-zero;
  not yet exercised here. Making the reconciliation tests first-class
  checks is S43's.
- The manifest is a precondition for pytest and the dagster asset CLI.
  CI (S50) needs dbt parse before its tests.
- dbt re-parses fully on each Dagster run, because the profile it sees
  differs from the one the last parse used. A few seconds a run.
- One run at a time also serialises backfill runs (S42). Runs started by
  dagster asset materialize, and dbt run by hand, bypass the queue.

## Rejected alternatives

enable_source_tests_as_checks. It would make the 24 source tests checks
on the extractor assets, but with this project it fails to build the
asset graph (a KeyError on an ephemeral model's key).

Rewriting the profile's path relative to transform/. It would break
every dbt command run from the repo root, which is how the project and
its docs run dbt.

A concurrency pool on the dbt and extractor assets. Pools limit steps,
not runs, and their limits live in instance config too; one run at a
time is simpler and covers both DuckDB files.

Custom asset keys by layer. Uniform, but a second naming scheme beside
dbt's schemas, with no reader asking for it.
