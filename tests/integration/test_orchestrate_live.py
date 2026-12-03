"""The Dagster resources against real S3 and the built warehouse.

Read-only: nothing is landed, so the landing_test/ redirect in this
directory's conftest does not apply. The resources read landing/, the prefix
dbt reads. Needs a live AWS session and data/warehouse.duckdb from dbt build.
"""

from __future__ import annotations

from typing import Any, Iterator

import pytest
from dagster import build_resources

from orchestrate.definitions import defs

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def resources() -> Iterator[Any]:
    """The resources as Dagster hands them to an asset: EnvVar resolved."""
    with build_resources(defs.resources or {}) as built:
        yield built


def test_landing_lists_committed_batches(resources: Any) -> None:
    landing = resources.landing
    assert len(landing.committed_batches("cms_part_d")) == 12
    # NPPES lands a batch on every run (ADR-023 keeps them all), so only the
    # floor is stable; CMS has exactly one per release year.
    assert len(landing.committed_batches("nppes")) >= 1


def test_warehouse_reads_a_staging_view_over_s3(resources: Any) -> None:
    warehouse = resources.warehouse
    with warehouse.get_connection() as con:
        row = con.execute("select count(*) from dev.stg_cms__part_d_claims").fetchone()
    assert row == (10_871,)
