"""Extractor assets: one per landing-zone table.

Each asset is wiring, as ingest/cli.py is: the logic that decides what the
data means stays in ingest/sources/, tested there. The assets differ from the
CLI only in where their plumbing comes from (Dagster resources) and in the
run id and triggered_by they stamp on the run log.

Keys are ["landing", <table>]: the keys dagster-dbt gives the tables of the
dbt source `landing` (transform/models/staging/_landing__sources.yml). At
S40 the staging models attach to these assets with no mapping code, and a
test holds the two lists together.

NPPES depends on CMS because the NPIs it looks up are read from the landed
CMS data. The two Postgres tables are independent, as in the CLI.

Two assets are partitioned (ADR-030). CMS by release year: a partition lands
that year's release again, as `pah-ingest cms --year` does, and staging keeps
the latest batch of each year (ADR-024). Patient events by arrival day: a
partition lands the rows whose created_at falls on that UTC day, never the
events that happened on it (ADR-018). Neither reads or moves a checkpoint;
the watermark stays with the CLI.
"""

# No `from __future__ import annotations` here: Dagster inspects the context
# parameter's annotation at definition time, and a string fails its check.

from contextlib import contextmanager
from typing import Iterator

import structlog
from dagster import (
    AssetExecutionContext,
    AssetKey,
    BackfillPolicy,
    DailyPartitionsDefinition,
    MaterializeResult,
    MetadataValue,
    StaticPartitionsDefinition,
    asset,
)

from ingest.core.cache import JsonCache
from ingest.core.http import HttpClient
from ingest.sources import app_postgres, cms_part_d, nppes
from orchestrate.resources import IngestStateResource, LandingBucketResource

GROUP = "landing"
CMS_KEY = AssetKey([GROUP, "cms_part_d"])
NPPES_KEY = AssetKey([GROUP, "nppes"])

PATIENTS = next(t for t in app_postgres.TABLES if t.name == "patients")
EVENTS = next(t for t in app_postgres.TABLES if t.name == "patient_events")

#: Release years in the CMS catalog. A new release is a one-line change here;
#: a live test compares the list with the catalog. Static until the CMS
#: sensor (S44) can register years itself.
CMS_RELEASE_YEARS = tuple(str(year) for year in range(2013, 2025))
cms_release_years = StaticPartitionsDefinition(list(CMS_RELEASE_YEARS))

#: UTC days on which patient events arrived (created_at). The study window
#: opens on 2019-01-01; the last partition is the last closed day.
event_arrival_days = DailyPartitionsDefinition(start_date="2019-01-01", timezone="UTC")


class ReleaseNotInCatalog(LookupError):
    """A partition year with no release in the CMS catalog."""


@contextmanager
def _bound(context: AssetExecutionContext) -> Iterator[None]:
    """The Dagster run id on every ingest log line, as the CLI binds its own."""
    with structlog.contextvars.bound_contextvars(run_id=context.run.run_id):
        yield


def _result(
    landing: LandingBucketResource, source: str, rows: int, **extra: MetadataValue
) -> MaterializeResult:
    return MaterializeResult(
        metadata={
            "status": MetadataValue.text("landed" if rows else "no new rows"),
            "rows_landed": MetadataValue.int(rows),
            "committed_batches": MetadataValue.int(
                len(landing.committed_batches(source))
            ),
            "landing_uri": MetadataValue.text(landing.uri(source)),
            **extra,
        }
    )


@asset(
    key=CMS_KEY,
    partitions_def=cms_release_years,
    # One year per run: each year is its own batch and its own run-log row,
    # so a failed year fails alone.
    backfill_policy=BackfillPolicy.multi_run(max_partitions_per_run=1),
    group_name=GROUP,
    kinds={"python", "s3"},
    description="CMS Part D prescribers for the PAH molecules, one release "
    "year per partition, landed as one batch.",
)
def cms_part_d_landing(
    context: AssetExecutionContext,
    landing: LandingBucketResource,
    ingest_state: IngestStateResource,
) -> MaterializeResult:
    year = context.partition_key
    runlog = ingest_state.runlog(context.run.run_id)
    with _bound(context):
        vocabulary = cms_part_d.DrugVocabulary.from_csv()
        with HttpClient(
            source="cms_part_d", base_url=cms_part_d.CMS_BASE_URL
        ) as client:
            # The catalog lookup sits inside the attempt, as in the CLI's
            # --year path, so a year missing from it is a failed row.
            with runlog.attempt("cms_part_d") as attempt:
                releases = cms_part_d.releases_by_year(
                    cms_part_d.discover_datasets(client)
                )
                if year not in releases:
                    raise ReleaseNotInCatalog(f"no CMS release for {year}")
                _batch, part, _ = cms_part_d.land_release(
                    client,
                    releases[year],
                    vocabulary,
                    landing.writer(),
                    attempt=attempt,
                )
    return _result(
        landing,
        "cms_part_d",
        part.row_count,
        release_year=MetadataValue.text(year),
        dataset_uuid=MetadataValue.text(releases[year].uuid),
    )


@asset(
    key=NPPES_KEY,
    deps=[CMS_KEY],
    group_name=GROUP,
    kinds={"python", "s3"},
    description="NPPES registry lookups for every prescriber NPI in the landed "
    "CMS data: one batch per run, served from the 30-day cache where it can.",
)
def nppes_landing(
    context: AssetExecutionContext,
    landing: LandingBucketResource,
    ingest_state: IngestStateResource,
) -> MaterializeResult:
    cache = JsonCache(namespace="nppes")
    runlog = ingest_state.runlog(context.run.run_id)
    with _bound(context):
        # As in the CLI: the NPI read sits inside the attempt, so failing to
        # read the landed CMS data is a failed nppes row, not no row at all.
        with runlog.attempt("nppes") as attempt:
            npis = nppes.distinct_npis_from_landing(landing.bucket)
            with HttpClient(source="nppes", base_url=nppes.NPPES_BASE_URL) as client:
                _batch, part, _ = nppes.land_npis(
                    client, npis, landing.writer(), attempt=attempt, cache=cache
                )
    return _result(
        landing,
        "nppes",
        part.row_count,
        cache_hits=MetadataValue.int(cache.hits),
    )


@asset(
    key=AssetKey([GROUP, PATIENTS.source_id]),
    group_name=GROUP,
    kinds={"python", "postgres", "s3"},
    description="Application Postgres table patients, extracted incrementally "
    "on created_at (ADR-018).",
)
def app_postgres_patients_landing(
    context: AssetExecutionContext,
    landing: LandingBucketResource,
    ingest_state: IngestStateResource,
) -> MaterializeResult:
    with _bound(context):
        outcome = app_postgres.extract_table(
            PATIENTS,
            landing.writer(),
            ingest_state.store(),
            runlog=ingest_state.runlog(context.run.run_id),
        )
    rows = sum(p.row_count for p in outcome[1]) if outcome else 0
    return _result(landing, PATIENTS.source_id, rows)


@asset(
    key=AssetKey([GROUP, EVENTS.source_id]),
    partitions_def=event_arrival_days,
    # Any range in one run and one batch: a five-year backfill is one
    # query, not 1,800 runs.
    backfill_policy=BackfillPolicy.single_run(),
    group_name=GROUP,
    kinds={"python", "postgres", "s3"},
    description="Application Postgres table patient_events, one arrival day "
    "(created_at, UTC) per partition (ADR-030).",
)
def app_postgres_patient_events_landing(
    context: AssetExecutionContext,
    landing: LandingBucketResource,
    ingest_state: IngestStateResource,
) -> MaterializeResult:
    window = context.partition_time_window
    with _bound(context):
        outcome = app_postgres.extract_window(
            EVENTS,
            window.start,
            window.end,
            landing.writer(),
            runlog=ingest_state.runlog(context.run.run_id),
        )
    rows = sum(p.row_count for p in outcome[1]) if outcome else 0
    return _result(
        landing,
        EVENTS.source_id,
        rows,
        window_from=MetadataValue.text(window.start.isoformat()),
        window_to=MetadataValue.text(window.end.isoformat()),
        arrival_days=MetadataValue.int(len(context.partition_keys)),
    )


extractor_assets = [
    cms_part_d_landing,
    nppes_landing,
    app_postgres_patients_landing,
    app_postgres_patient_events_landing,
]
