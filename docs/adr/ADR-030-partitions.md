# ADR-030: Partitions by CMS release year and by event arrival day

Status: Accepted, plan S41
Amends: the plan's S41 line ("daily on patient events, yearly on CMS
release"), which did not say what a day of events is
Related: ADR-018 (watermarks on ingestion time), ADR-021 (staging
resolves the landing zone), ADR-024 (claims replace whole release
years), ADR-025 (events merge on event_id), ADR-028 (extractor assets),
ADR-029 (one run at a time)

## Context

ADR-018 and ADR-025 settled that new data is found by when it arrived
(created_at) or by identity (event_id), never by when the event
happened. A daily partition on patient events had to fit that. In the
synthetic data created_at is the event's timestamp plus one day, so
arrival days run from 2019-01-02 to 2024-01-01, stamped at midnight
UTC.

CMS publishes one release per data year. ADR-024 already makes landing a
year again harmless: staging keeps the latest batch of each year, and
the claims fact replaces that year whole.

## Decision

- landing/app_postgres_patient_events is partitioned by UTC arrival
  day, from 2019-01-01 to the last closed day. A partition, or a range
  of them, lands the rows with created_at in [start, end) through
  ingest/sources/app_postgres.extract_window. It reads and writes no
  checkpoint; the watermark stays with the CLI. A window whose end is
  not at or before now() - 1 minute on the database clock is refused
  and logged as failed, for the commit-order reason ADR-018 gives.
- Any range of event days is one run and one batch
  (BackfillPolicy.single_run); Dagster still records each day.
- landing/cms_part_d is partitioned by release year, a static list from
  2013 to 2024. A partition lands that year's release again, found in
  the catalog by its temporal end date, with no checkpoint, one year per
  run (BackfillPolicy.multi_run of 1). A year not in the catalog fails
  with that message and a failed run-log row.
- Patients, NPPES and the dbt assets stay unpartitioned; the dbt assets
  read every partition.

## Evidence

- Events: 2021-03-02 landed 58 rows and 2021-09-11 landed 47, each the
  database's count of arrivals that day. Against a local Postgres, the
  window tests landed exactly the arrivals, landed them again as a new
  batch, returned nothing for a quiet day and refused an open window.
- CMS: a two-year backfill made two runs, held one at a time by the
  queue; 2020 landed 1,169 rows and 2021 1,202, matching staging.
- No checkpoint moved. After dbt build (PASS=213) staging and both facts
  kept their counts over the re-landed years and days.
- A live test compared the static years with the CMS catalog and passed.
- Mutations: an exclusive window start, no closed-window check, naive
  bounds, a later first day, a 2025 partition, a per-day backfill and a
  silent missing year each failed a test (session log, S41).

## Consequences

- Two ways to extract events: the CLI's watermark and Dagster's
  partitions. They do not share state, so both may land the same rows;
  staging and the merge absorb that, but the landing zone grows with
  every re-run.
- Every day after the last arrival is a partition that lands nothing,
  and the list grows by one each day. A daily schedule (S44) would
  materialise yesterday.
- A new CMS release is a one-line change to the list, and the live
  catalog test fails until it is made. Dynamic partitions, registered by
  the CMS sensor, are S44's to weigh.
- The CLI's --year path matches a release by title, which
  _release_year's comment calls unreliable for 2024; the partition
  matches by temporal end date, as the full backfill does. Left as is.
- backfill_policy is a beta parameter in Dagster 1.13.
- Runs on this machine depend on a live SSO session; an expired token
  fails the secret fetch before any work (seen at S41).

## Rejected alternatives

Partitions by the day the event happened. It reads naturally, but it
would make business time the extraction key for this path, against
ADR-018, and a late arrival would need its old day run again.

Partitioning fct_patient_events through dbt vars. It reverses ADR-025's
identity merge for a gain the merge already gives.

Dynamic CMS partitions now. They need something to register years,
which is the S44 sensor's job.

A yearly time-window partition set for CMS. It would already list 2025
as missing, though CMS will not publish 2025 data until 2027.

One run per event day. A five-year backfill would be about 1,800 runs
through a queue of one.
