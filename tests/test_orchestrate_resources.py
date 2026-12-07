"""The Dagster scaffold: the code location loads and the resources behave.

No network and no AWS: credentials are fake values in the environment, the
warehouse is a temporary DuckDB file and the S3 listing is a stub. The live
counterparts are in tests/integration/test_orchestrate_live.py.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Iterator

import duckdb
import pytest
from botocore.exceptions import ProfileNotFound
from dagster import Definitions

from orchestrate.resources import (
    AwsSessionResource,
    LandingBucketResource,
    WarehouseResource,
)

FAKE_KEY = "AKIAORCHESTRATETEST0"


@pytest.fixture
def no_aws_files(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Point boto3 away from ~/.aws so no real profile can answer."""
    monkeypatch.setenv("AWS_CONFIG_FILE", str(tmp_path / "config"))
    monkeypatch.setenv("AWS_SHARED_CREDENTIALS_FILE", str(tmp_path / "credentials"))
    monkeypatch.delenv("AWS_PROFILE", raising=False)
    # With this set, botocore treats environment keys as refreshable and
    # rejects them once the time has passed (left over from an export).
    monkeypatch.delenv("AWS_CREDENTIAL_EXPIRATION", raising=False)


@pytest.fixture
def env_keys(monkeypatch: pytest.MonkeyPatch, no_aws_files: None) -> None:
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", FAKE_KEY)
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "fake-secret")
    monkeypatch.setenv("AWS_SESSION_TOKEN", "fake-token")


@pytest.fixture
def warehouse_file(tmp_path: Path) -> str:
    path = str(tmp_path / "warehouse.duckdb")
    with duckdb.connect(path) as con:
        con.execute("create schema dev; create table dev.t as select 1 as a")
    return path


def test_definitions_load(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LANDING_BUCKET", "a-bucket")
    from orchestrate.definitions import defs

    Definitions.validate_loadable(defs)
    assert set(defs.resources or {}) == {
        "aws",
        "dbt",
        "ingest_state",
        "landing",
        "warehouse",
    }


def test_environment_keys_win_over_the_profile(env_keys: None) -> None:
    # The profile does not exist: reaching for it would raise ProfileNotFound.
    aws = AwsSessionResource(profile="no-such-profile")
    credentials = aws.session().get_credentials()
    assert credentials is not None
    assert credentials.access_key == FAKE_KEY


def test_profile_is_used_without_environment_keys(
    monkeypatch: pytest.MonkeyPatch, no_aws_files: None
) -> None:
    monkeypatch.delenv("AWS_ACCESS_KEY_ID", raising=False)
    aws = AwsSessionResource(profile="no-such-profile")
    with pytest.raises(ProfileNotFound):
        aws.session()


def test_warehouse_opens_read_only(env_keys: None, warehouse_file: str) -> None:
    warehouse = WarehouseResource(database=warehouse_file, aws=AwsSessionResource())
    with warehouse.get_connection() as con:
        assert con.execute("select a from dev.t").fetchall() == [(1,)]
        with pytest.raises(duckdb.InvalidInputException):
            con.execute("create table dev.u (a integer)")


def test_warehouse_releases_the_file(env_keys: None, warehouse_file: str) -> None:
    warehouse = WarehouseResource(database=warehouse_file, aws=AwsSessionResource())
    with warehouse.get_connection():
        pass
    # A writer can open the file once the block has exited.
    with duckdb.connect(warehouse_file) as con:
        con.execute("create table dev.u (a integer)")


def test_warehouse_session_is_utc_with_a_landing_secret(
    env_keys: None, warehouse_file: str
) -> None:
    warehouse = WarehouseResource(database=warehouse_file, aws=AwsSessionResource())
    with warehouse.get_connection() as con:
        assert con.execute("select current_setting('TimeZone')").fetchone() == ("UTC",)
        secrets = con.execute("select name, type from duckdb_secrets()").fetchall()
    assert secrets == [("landing", "s3")]


class FakePaginator:
    def __init__(self, keys: list[str]) -> None:
        self._keys = keys
        self.prefix: str | None = None

    def paginate(self, *, Bucket: str, Prefix: str) -> Iterator[dict[str, Any]]:
        self.prefix = Prefix
        yield {"Contents": [{"Key": k} for k in self._keys[:2]]}
        yield {"Contents": [{"Key": k} for k in self._keys[2:]]}
        yield {}  # an empty page carries no Contents


class FakeS3Client:
    def __init__(self, paginator: FakePaginator) -> None:
        self._paginator = paginator

    def get_paginator(self, name: str) -> FakePaginator:
        assert name == "list_objects_v2"
        return self._paginator


def test_committed_batches_need_a_manifest(monkeypatch: pytest.MonkeyPatch) -> None:
    keys = [
        "landing/cms_part_d/dt=2026-11-02/batch=aaa/part-0.parquet",
        "landing/cms_part_d/dt=2026-11-02/batch=aaa/_manifest.json",
        "landing/cms_part_d/dt=2026-11-03/batch=bbb/part-0.parquet",
        "landing/cms_part_d/dt=2026-11-04/batch=ccc/part-0.parquet",
        "landing/cms_part_d/dt=2026-11-04/batch=ccc/_manifest.json",
    ]
    paginator = FakePaginator(keys)
    monkeypatch.setattr(
        LandingBucketResource, "client", lambda self: FakeS3Client(paginator)
    )
    landing = LandingBucketResource(bucket="b", aws=AwsSessionResource())

    assert landing.committed_batches("cms_part_d") == ["aaa", "ccc"]
    assert paginator.prefix == "landing/cms_part_d/"
    assert landing.uri("cms_part_d") == "s3://b/landing/cms_part_d/"
