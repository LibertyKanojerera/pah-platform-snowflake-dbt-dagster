"""The extractor assets: keys, dependencies and wiring.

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
from dagster import AssetKey, materialize

from ingest.core.landing import LandedPart
from ingest.core.runlog import Attempt, RunLog
from orchestrate.assets import extract
from orchestrate.assets.extract import (
    CMS_KEY,
    NPPES_KEY,
    cms_part_d_landing,
    extractor_assets,
    nppes_landing,
    postgres_landing,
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


def test_cms_lands_and_logs_under_the_dagster_run(
    monkeypatch: pytest.MonkeyPatch, resources: dict[str, Any]
) -> None:
    def land_all_releases(
        client: Any, vocabulary: Any, writer: Any, store: Any, *, runlog: RunLog
    ) -> dict[str, int]:
        assert writer == "writer"
        with runlog.attempt("cms_part_d") as attempt:
            attempt.mark_no_new_rows()
        return {"2024": 5, "2023": 10}

    monkeypatch.setattr(extract.cms_part_d, "land_all_releases", land_all_releases)
    result = materialize([cms_part_d_landing], resources=resources)

    assert _metadata(result) == {
        "status": "landed",
        "rows_landed": 15,
        "committed_batches": 2,
        "landing_uri": "s3://a-bucket/landing/cms_part_d/",
        "releases_landed": "2023, 2024",
    }
    assert _log_rows(resources) == [
        ("cms_part_d", "no_new_rows", result.run_id, "dagster")
    ]


def test_a_failed_extraction_fails_the_asset(
    monkeypatch: pytest.MonkeyPatch, resources: dict[str, Any]
) -> None:
    def land_all_releases(*args: Any, **kwargs: Any) -> dict[str, int]:
        raise RuntimeError("catalog unreachable")

    monkeypatch.setattr(extract.cms_part_d, "land_all_releases", land_all_releases)
    result = materialize(
        [cms_part_d_landing], resources=resources, raise_on_error=False
    )

    assert not result.success
    assert result.get_asset_materialization_events() == []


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


def test_postgres_with_nothing_new_reports_it(
    monkeypatch: pytest.MonkeyPatch, resources: dict[str, Any]
) -> None:
    monkeypatch.setattr(
        extract.app_postgres, "extract_table", lambda *args, **kwargs: None
    )
    result = materialize(postgres_landing, resources=resources)

    events = result.get_asset_materialization_events()
    assert len(events) == 2
    for event in events:
        metadata = event.materialization.metadata
        assert metadata["status"].value == "no new rows"
        assert metadata["rows_landed"].value == 0
