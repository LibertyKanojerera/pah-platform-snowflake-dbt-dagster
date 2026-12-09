"""The extractor assets: keys, dependencies, partitions and wiring.

The source functions are replaced, so nothing reaches CMS, NPPES, Postgres
or S3; what is tested is the asset layer itself. The run log is real: a
DuckDB file in a temporary directory, so the run id and triggered_by that
reach ingestion_log are the ones Dagster supplies.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import duckdb
import pytest
import yaml
from dagster import AssetKey, BackfillPolicy, materialize

from ingest.core.landing import LandedPart
from ingest.core.runlog import Attempt
from orchestrate.assets import extract
from orchestrate.assets.extract import (
    CMS_KEY,
    NPPES_KEY,
    app_postgres_patient_events_landing,
    app_postgres_patients_landing,
    cms_part_d_landing,
    extractor_assets,
    nppes_landing,
)
from orchestrate.resources import (
    AwsSessionResource,
    IngestStateResource,
    LandingBucketResource,
)

SOURCES_YML = (
    Path(__file__).resolve().parents[1]
    / "transform/models/staging/_landing__sources.yml"
)


@pytest.fixture
def resources(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> dict[str, Any]:
    """Resources whose S3 side is stubbed and whose run log is a temp file."""
    monkeypatch.setattr(LandingBucketResource, "writer", lambda self: "writer")
    monkeypatch.setattr(
        LandingBucketResource, "committed_batches", lambda self, source: ["a", "b"]
    )
    aws = AwsSessionResource()
    return {
        "aws": aws,
        "landing": LandingBucketResource(bucket="a-bucket", aws=aws),
        "ingest_state": IngestStateResource(path=str(tmp_path / "state.duckdb")),
    }


def _metadata(result: Any) -> dict[str, Any]:
    (event,) = result.get_asset_materialization_events()
    return {k: v.value for k, v in event.materialization.metadata.items()}


def _log_rows(resources: dict[str, Any]) -> list[tuple[Any, ...]]:
    with duckdb.connect(resources["ingest_state"].path, read_only=True) as con:
        return con.execute(
            "select source, status, run_id, triggered_by from ingestion_log"
        ).fetchall()


def test_extractor_keys_are_the_dbt_landing_sources() -> None:
    sources = yaml.safe_load(SOURCES_YML.read_text())["sources"]
    (landing,) = [s for s in sources if s["name"] == "landing"]
    expected = {AssetKey(["landing", t["name"]]) for t in landing["tables"]}

    assert {key for a in extractor_assets for key in a.keys} == expected


def test_only_nppes_depends_on_cms() -> None:
    parents = {
        key: set(deps) for a in extractor_assets for key, deps in a.asset_deps.items()
    }

    assert parents.pop(NPPES_KEY) == {CMS_KEY}
    assert all(not p for p in parents.values())


class FakeDataset:
    uuid = "uuid-2020"


@pytest.fixture
def catalog(monkeypatch: pytest.MonkeyPatch) -> list[Any]:
    """A CMS catalog holding only the 2020 release; records what is landed."""
    landed: list[Any] = []

    def land_release(
        client: Any, dataset: Any, vocabulary: Any, writer: Any, *, attempt: Attempt
    ) -> tuple[None, LandedPart, list[dict[str, Any]]]:
        assert writer == "writer"
        landed.append(dataset)
        part = LandedPart(key="k", row_count=15, byte_count=1, sha256="0")
        attempt.record_landed([part], manifest_key="landing/cms_part_d/m")
        return None, part, []

    monkeypatch.setattr(extract.cms_part_d, "discover_datasets", lambda client: [])
    monkeypatch.setattr(
        extract.cms_part_d, "releases_by_year", lambda ds: {"2020": FakeDataset()}
    )
    monkeypatch.setattr(extract.cms_part_d, "land_release", land_release)
    return landed


def test_partitions_are_release_years_and_arrival_days() -> None:
    years = cms_part_d_landing.partitions_def
    days = app_postgres_patient_events_landing.partitions_def
    assert years is not None and days is not None

    assert years.get_partition_keys() == [str(y) for y in range(2013, 2025)]
    assert days.get_first_partition_key() == "2019-01-01"
    assert days.timezone == "UTC"  # type: ignore[attr-defined]
    assert nppes_landing.partitions_def is None
    assert app_postgres_patients_landing.partitions_def is None


def test_backfills_run_a_year_at_a_time_and_any_day_range_at_once() -> None:
    assert cms_part_d_landing.backfill_policy == BackfillPolicy.multi_run(
        max_partitions_per_run=1
    )
    assert (
        app_postgres_patient_events_landing.backfill_policy
        == BackfillPolicy.single_run()
    )


def test_cms_lands_the_partition_year_under_the_dagster_run(
    catalog: list[Any], resources: dict[str, Any]
) -> None:
    result = materialize(
        [cms_part_d_landing], resources=resources, partition_key="2020"
    )

    assert [d.uuid for d in catalog] == ["uuid-2020"]
    assert _metadata(result) == {
        "status": "landed",
        "rows_landed": 15,
        "committed_batches": 2,
        "landing_uri": "s3://a-bucket/landing/cms_part_d/",
        "release_year": "2020",
        "dataset_uuid": "uuid-2020",
    }
    assert _log_rows(resources) == [("cms_part_d", "success", result.run_id, "dagster")]


def test_a_year_missing_from_the_catalog_fails_and_is_logged(
    catalog: list[Any], resources: dict[str, Any]
) -> None:
    result = materialize(
        [cms_part_d_landing],
        resources=resources,
        partition_key="2013",
        raise_on_error=False,
    )

    assert not result.success
    (failure,) = result.get_step_failure_events()
    assert "no CMS release for 2013" in str(failure.step_failure_data.error)
    assert catalog == []
    assert result.get_asset_materialization_events() == []
    assert _log_rows(resources) == [("cms_part_d", "failed", result.run_id, "dagster")]


class FakeCache:
    hits = 2

    def __init__(self, *, namespace: str) -> None:
        assert namespace == "nppes"


def test_nppes_records_its_attempt_and_cache_hits(
    monkeypatch: pytest.MonkeyPatch, resources: dict[str, Any]
) -> None:
    def land_npis(
        client: Any, npis: list[str], writer: Any, *, attempt: Attempt, cache: Any
    ) -> tuple[None, LandedPart, list[dict[str, Any]]]:
        assert npis == ["1000000001", "1000000002"]
        part = LandedPart(key="k", row_count=2, byte_count=1, sha256="0")
        attempt.record_landed([part], manifest_key="landing/nppes/m")
        return None, part, []

    monkeypatch.setattr(extract, "JsonCache", FakeCache)
    monkeypatch.setattr(
        extract.nppes,
        "distinct_npis_from_landing",
        lambda bucket: ["1000000001", "1000000002"],
    )
    monkeypatch.setattr(extract.nppes, "land_npis", land_npis)
    result = materialize([nppes_landing], resources=resources)

    assert _metadata(result)["rows_landed"] == 2
    assert _metadata(result)["cache_hits"] == 2
    assert _log_rows(resources) == [("nppes", "success", result.run_id, "dagster")]


@pytest.fixture
def windows(monkeypatch: pytest.MonkeyPatch) -> list[tuple[Any, Any]]:
    """Records the windows the events asset asks for; nothing arrives."""
    seen: list[tuple[Any, Any]] = []

    def extract_window(
        table: Any, start: Any, end: Any, writer: Any, **kw: Any
    ) -> None:
        assert table.name == "patient_events" and writer == "writer"
        seen.append((start.isoformat(), end.isoformat()))
        return None

    monkeypatch.setattr(extract.app_postgres, "extract_window", extract_window)
    return seen


def test_an_events_partition_is_one_utc_arrival_day(
    windows: list[tuple[Any, Any]], resources: dict[str, Any]
) -> None:
    result = materialize(
        [app_postgres_patient_events_landing],
        resources=resources,
        partition_key="2021-03-02",
    )

    assert windows == [("2021-03-02T00:00:00+00:00", "2021-03-03T00:00:00+00:00")]
    metadata = _metadata(result)
    assert metadata["status"] == "no new rows"
    assert metadata["arrival_days"] == 1


def test_a_range_of_arrival_days_is_one_window(
    windows: list[tuple[Any, Any]], resources: dict[str, Any]
) -> None:
    result = materialize(
        [app_postgres_patient_events_landing],
        resources=resources,
        tags={
            "dagster/asset_partition_range_start": "2021-03-01",
            "dagster/asset_partition_range_end": "2021-03-07",
        },
    )

    assert windows == [("2021-03-01T00:00:00+00:00", "2021-03-08T00:00:00+00:00")]
    # One query, but each day is recorded as materialised.
    events = result.get_asset_materialization_events()
    assert sorted(e.partition for e in events) == [f"2021-03-0{d}" for d in range(1, 8)]
    assert {e.materialization.metadata["arrival_days"].value for e in events} == {7}


def test_patients_with_nothing_new_reports_it(
    monkeypatch: pytest.MonkeyPatch, resources: dict[str, Any]
) -> None:
    monkeypatch.setattr(
        extract.app_postgres, "extract_table", lambda *args, **kwargs: None
    )
    result = materialize([app_postgres_patients_landing], resources=resources)

    metadata = _metadata(result)
    assert metadata["status"] == "no new rows"
    assert metadata["rows_landed"] == 0
