"""The Dagster code location: `uv run dagster dev` loads `defs` from here.

S38 added the resources, S39 the extractor assets, S40 the dbt project.

Configuration comes from the environment, which `dagster dev` fills from
.env in the working directory: LANDING_BUCKET as for dbt, AWS_PROFILE with
the dbt profile's default.

Steps run in process, one at a time. Both DuckDB files take one writer, and
the ingest state file is written by every extractor; on one machine,
parallel steps would buy lock conflicts and little else. Runs are queued
one at a time by the instance (.dagster_home/dagster.yaml, ADR-029).
"""

from __future__ import annotations

import os

from dagster import Definitions, EnvVar, in_process_executor
from dagster_dbt import DbtCliResource

from orchestrate.assets.extract import extractor_assets
from orchestrate.assets.transform import dbt_models
from orchestrate.project import dbt_project, warehouse_path
from orchestrate.resources import (
    AwsSessionResource,
    IngestStateResource,
    LandingBucketResource,
    WarehouseResource,
)

aws = AwsSessionResource(
    region="us-east-1",
    profile=os.environ.get("AWS_PROFILE", "pah-admin"),
)

defs = Definitions(
    assets=[*extractor_assets, dbt_models],
    resources={
        "aws": aws,
        "landing": LandingBucketResource(bucket=EnvVar("LANDING_BUCKET"), aws=aws),
        "ingest_state": IngestStateResource(),
        "warehouse": WarehouseResource(database=str(warehouse_path()), aws=aws),
        "dbt": DbtCliResource(project_dir=dbt_project),
    },
    executor=in_process_executor,
)
