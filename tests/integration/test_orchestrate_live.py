"""The Dagster resources and partitions against real S3, the built warehouse
and the live CMS catalog.

Read-only: nothing is landed, so the landing_test/ redirect in this
directory's conftest does not apply. The resources read landing/, the prefix
dbt reads. Needs a live AWS session and data/warehouse.duckdb from dbt build.
"""

from __future__ import annotations

from typing import Any, Iterator

import pytest
from dagster import build_resources

from ingest.core.http import HttpClient
from ingest.sources import cms_part_d
from orchestrate.assets.extract import CMS_RELEASE_YEARS
from orchestrate.definitions import defs

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def resources() -> Iterator[Any]:
    """The resources as Dagster hands them to an asset: EnvVar resolved."""
    with build_resources(defs.resources or {}) as built:
        yield built


def test_landing_lists_committed_batches(resources: Any) -> None:
    landing = resources.landing
    # A partition run lands its year again (ADR-030) and NPPES lands a batch
    # per run (ADR-023), so only the floors are stable: one batch per release
    # year, one NPPES lookup.
    assert len(landing.committed_batches("cms_part_d")) >= len(CMS_RELEASE_YEARS)
    assert len(landing.committed_batches("nppes")) >= 1


def test_cms_partitions_are_the_catalog_release_years() -> None:
    """Fails the day CMS publishes a year the partitions do not list."""
    with HttpClient(source="cms_part_d", base_url=cms_part_d.CMS_BASE_URL) as client:
        releases = cms_part_d.releases_by_year(cms_part_d.discover_datasets(client))

    assert tuple(releases) == CMS_RELEASE_YEARS


def test_warehouse_reads_a_staging_view_over_s3(resources: Any) -> None:
    warehouse = resources.warehouse
    with warehouse.get_connection() as con:
        row = con.execute("select count(*) from dev.stg_cms__part_d_claims").fetchone()
    assert row == (10_871,)
