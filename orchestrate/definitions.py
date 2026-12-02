"""The Dagster code location: `uv run dagster dev` loads `defs` from here.

S38 is the scaffold: resources and no assets. Extractor assets arrive at S39
and the dbt assets at S40.

Configuration comes from the environment, which `dagster dev` fills from
.env in the working directory: LANDING_BUCKET as for dbt, AWS_PROFILE with
the dbt profile's default.
"""

from __future__ import annotations

import os

from dagster import Definitions, EnvVar

from orchestrate.resources import (
    AwsSessionResource,
    LandingBucketResource,
    WarehouseResource,
)

aws = AwsSessionResource(
    region="us-east-1",
    profile=os.environ.get("AWS_PROFILE", "pah-admin"),
)

defs = Definitions(
    resources={
        "aws": aws,
        "landing": LandingBucketResource(bucket=EnvVar("LANDING_BUCKET"), aws=aws),
        "warehouse": WarehouseResource(
            database=os.environ.get("DBT_DUCKDB_PATH", "data/warehouse.duckdb"),
            aws=aws,
        ),
    },
)
