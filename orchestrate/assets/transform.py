"""The dbt project as Dagster assets: models and seeds as assets, data tests
as asset checks, all from the manifest.

Lineage is read from dbt, not written here. Staging models select from the
dbt source `landing`, whose tables dagster-dbt keys ["landing", <table>],
the keys the extractor assets carry (ADR-028), so the graph runs from the
extractors through to the marts with no mapping code.

One step runs `dbt build` for whatever is selected, so dbt's own ordering,
tests and unit tests apply as they do from the command line.
"""

# No `from __future__ import annotations` here: Dagster inspects the context
# parameter's annotation at definition time, and a string fails its check.

import os
from contextlib import contextmanager
from typing import Any, Iterator, Mapping

from dagster import AssetExecutionContext
from dagster_dbt import DagsterDbtTranslator, DbtCliResource, dbt_assets

from orchestrate.project import dbt_project, warehouse_path

dbt_project.prepare_if_dev()


class LayerTranslator(DagsterDbtTranslator):
    """Groups by layer: the folder under models/, or `seeds`."""

    def get_group_name(self, dbt_resource_props: Mapping[str, Any]) -> str | None:
        if dbt_resource_props["resource_type"] == "seed":
            return "seeds"
        return str(dbt_resource_props["fqn"][1])


@contextmanager
def absolute_warehouse_path() -> Iterator[None]:
    """DBT_DUCKDB_PATH made absolute for the dbt process started inside.

    dbt runs from transform/ (see orchestrate/project.py). The variable is
    set only while the process starts, which is when it copies the
    environment, and restored after.
    """
    previous = os.environ.get("DBT_DUCKDB_PATH")
    os.environ["DBT_DUCKDB_PATH"] = str(warehouse_path())
    try:
        yield
    finally:
        if previous is None:
            del os.environ["DBT_DUCKDB_PATH"]
        else:
            os.environ["DBT_DUCKDB_PATH"] = previous


@dbt_assets(
    manifest=dbt_project.manifest_path,
    project=dbt_project,
    dagster_dbt_translator=LayerTranslator(),
)
def dbt_models(context: AssetExecutionContext, dbt: DbtCliResource) -> Iterator[Any]:
    with absolute_warehouse_path():
        invocation = dbt.cli(["build"], context=context)
    yield from invocation.stream()
