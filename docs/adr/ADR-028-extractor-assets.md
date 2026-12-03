# ADR-028: Extractor assets keyed as dbt sources, wiring only, in process

Status: Accepted, plan S39
Amends: the plan's S39 line ("one @asset per source"), now one asset per
landing table
Related: ADR-027 (Dagster resources), ADR-023 (provider history from every
NPPES batch), ADR-018 (watermarks on ingestion time), ADR-019 (provenance)

## Context

S39 puts the three ingestion sources under Dagster. Three questions came
with it: what the assets are called, how much of the ingest code they
take over, and whether their steps may run in parallel.

dagster-dbt names a dbt source table [source_name, table_name]
(default_asset_key_fn, read in 0.29.31). The landing zone is one dbt
source, `landing`, with four tables: cms_part_d, nppes,
app_postgres_patients and app_postgres_patient_events. The two Postgres
tables have separate checkpoints and fail independently.

ingest/cli.py is wiring by its own description: argument parsing and
resource setup around the functions in ingest/sources/, where the logic
and its tests live. Every extractor writes data/pah_local.duckdb, the
checkpoint and run-log file, which takes one writer at a time.

## Decision

- One asset per landing table, four in all, keyed ["landing", <table>].
  At S40 the staging models attach to them by key with no mapping code.
  A unit test compares the keys with _landing__sources.yml.
- landing/nppes depends on landing/cms_part_d, because the NPIs it looks
  up are read from the landed CMS data. The others are independent.
- The assets are wiring, as the CLI is. They call the same source
  functions with plumbing from resources. The six lines of NPPES wiring
  are repeated from cli.run_nppes rather than refactored into a shared
  function; nothing in ingest/ changes.
- Run-log rows carry the Dagster run id and triggered_by dagster.
- An asset materialises on every run, also when nothing was new, with
  status, rows landed, committed batches and the landing prefix as
  metadata; NPPES adds its cache hits, CMS the releases landed.
- The code location uses the in-process executor: one step at a time.
- No run config. A full refresh stays a CLI command.

## Evidence

- A live run materialised all four, NPPES after CMS. ingestion_log gained
  four rows under one run id, triggered_by dagster: three no_new_rows and
  NPPES with 2,239 rows. Checkpoints did not move.
- The second NPPES batch left int_providers__history at 2,239 versions
  and 2,239 observations, and dbt build passed 213, as ADR-023 predicts
  for cached lookups landed twice.
- Mutations: a renamed key, a dropped dependency, the run log stamped
  cli, a status that ignores row counts and a swallowed CMS call each
  failed a test (session log, S39).

## Consequences

- A dbt source table with no asset, or an asset with no dbt source,
  fails the key test.
- NPPES lands a batch on every materialisation, 2,239 rows, from the
  cache while entries are under 30 days old and from the API after that.
  A daily schedule would land one a day. Whether NPPES should run only
  after a new CMS release is a question for S44.
- One step at a time costs nothing measurable at this size. Two runs at
  once can still collide on the ingest file; that and serialising dbt
  against warehouse readers are S40's.
- Credentials resolve two ways in one run: landing writes environment
  first (ADR-027), the NPI read in ingest/core/duck.py profile first.
  Both work wherever only one of the two is set. Open for S50 (CI).

## Rejected alternatives

One asset for the whole Postgres source, or a multi-asset with two
outputs. One step would fail both tables for a fault in either, against
the separate checkpoints the CLI already keeps.

Calling cli.run_cms and cli.run_nppes with a built argparse Namespace.
It reuses argument handling, which is the part an orchestrator does not
need, and puts a fake command line inside the asset.

Refactoring the NPPES wiring into ingest/sources/nppes.py so the CLI and
the asset share it. Cleaner by six lines, but it changes tested ingest
code in a session about orchestration.

The multiprocess executor with a concurrency pool on the ingest file.
Pool limits live in instance configuration, under the gitignored
DAGSTER_HOME, so the limit would not be versioned with the code.
