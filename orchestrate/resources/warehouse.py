"""The DuckDB warehouse that dbt builds, opened read-only by default.

DuckDB allows one read-write process per file, or any number of read-only
ones, never both. dagster-duckdb's DuckDBResource always opens read-write
(and retries on the lock for a while), so an asset check that only reads
would block a dbt run, or wait on one. This resource opens read-only unless
a caller asks otherwise, and closes the connection when the block exits:
nothing in Dagster holds the file between steps.

A read-only connection still conflicts with a dbt run in progress, in both
directions. Serialising dbt against the readers is an S40 question.

The staging models are views over the S3 landing zone (ADR-020), so reading
them needs an S3 secret on the connection. Credentials come from the AWS
resource at connect time, as in ingest/core/duck.py, so a long-running
`dagster dev` never queries with credentials resolved at startup.
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator

import duckdb
from dagster import ConfigurableResource

from orchestrate.resources.aws import AwsSessionResource


class WarehouseResource(ConfigurableResource):
    """Short-lived DuckDB connections to the dbt warehouse."""

    database: str = "data/warehouse.duckdb"
    read_only: bool = True
    aws: AwsSessionResource

    @contextmanager
    def get_connection(self) -> Iterator[duckdb.DuckDBPyConnection]:
        credentials = self.aws.session().get_credentials()
        if credentials is None:
            raise RuntimeError(
                "no AWS credentials resolved; run "
                "`aws sts get-caller-identity --profile pah-admin` "
                "or `aws sso login --profile pah-admin`"
            )
        frozen = credentials.get_frozen_credentials()

        con = duckdb.connect(self.database, read_only=self.read_only)
        try:
            # The extensions the dbt profile loads. icu carries time zones:
            # UTC, as in the profile, so a date cast never depends on the host.
            con.execute(
                "INSTALL icu; LOAD icu; INSTALL httpfs; LOAD httpfs; "
                "INSTALL aws; LOAD aws; SET TimeZone = 'UTC';"
            )
            # CREATE SECRET takes no bind parameters. The values are
            # short-lived session credentials, held in memory only and never
            # logged.
            token = f"SESSION_TOKEN '{frozen.token}'," if frozen.token else ""
            con.execute(
                f"""
                CREATE SECRET landing (
                    TYPE s3,
                    KEY_ID '{frozen.access_key}',
                    SECRET '{frozen.secret_key}',
                    {token}
                    REGION '{self.aws.region}'
                )
                """
            )
            yield con
        finally:
            con.close()
