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
CMS data. The two Postgres tables are independent, with their own
checkpoints, as in the CLI.
"""

# No `from __future__ import annotations` here: Dagster inspects the context
# parameter's annotation at definition time, and a string fails its check.

from contextlib import contextmanager
from typing import Iterator

import structlog
from dagster import (
    AssetExecutionContext,
    AssetKey,
    AssetsDefinition,
    MaterializeResult,
    MetadataValue,
    asset,
)

from ingest.core.cache import JsonCache
from ingest.core.http import HttpClient
from ingest.sources import app_postgres, cms_part_d, nppes
from orchestrate.resources import IngestStateResource, LandingBucketResource

GROUP = "landing"
CMS_KEY = AssetKey([GROUP, "cms_part_d"])
NPPES_KEY = AssetKey([GROUP, "nppes"])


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
    group_name=GROUP,
    kinds={"python", "s3"},
    description="CMS Part D prescribers for the PAH molecules: every release "
    "newer than the checkpoint, one batch per release year.",
)
def cms_part_d_landing(
    context: AssetExecutionContext,
    landing: LandingBucketResource,
    ingest_state: IngestStateResource,
) -> MaterializeResult:
    with _bound(context):
        vocabulary = cms_part_d.DrugVocabulary.from_csv()
        with HttpClient(
            source="cms_part_d", base_url=cms_part_d.CMS_BASE_URL
        ) as client:
            landed = cms_part_d.land_all_releases(
                client,
                vocabulary,
                landing.writer(),
                ingest_state.store(),
                runlog=ingest_state.runlog(context.run.run_id),
            )
    return _result(
        landing,
        "cms_part_d",
        sum(landed.values()),
        releases_landed=MetadataValue.text(", ".join(sorted(landed)) or "none"),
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


def _postgres_asset(table: app_postgres.SourceTable) -> AssetsDefinition:
    @asset(
        key=AssetKey([GROUP, table.source_id]),
        group_name=GROUP,
        kinds={"python", "postgres", "s3"},
        description=f"Application Postgres table {table.name}, extracted "
        "incrementally on created_at (ADR-018).",
    )
    def _extract(
        context: AssetExecutionContext,
        landing: LandingBucketResource,
        ingest_state: IngestStateResource,
    ) -> MaterializeResult:
        with _bound(context):
            outcome = app_postgres.extract_table(
                table,
                landing.writer(),
                ingest_state.store(),
                runlog=ingest_state.runlog(context.run.run_id),
            )
        rows = sum(p.row_count for p in outcome[1]) if outcome else 0
        return _result(landing, table.source_id, rows)

    return _extract


postgres_landing = [_postgres_asset(table) for table in app_postgres.TABLES]

extractor_assets = [cms_part_d_landing, nppes_landing, *postgres_landing]
