"""The dbt project as Dagster assets: lineage, layers, checks, warehouse path.

Needs transform/target/manifest.json, which any dbt command writes (the
commit routine runs dbt parse). dbt itself is not run: the step that would
start it is given a stand-in resource, so what is tested is the wiring.
"""

from __future__ import annotations

import json
import os
from collections import Counter
from pathlib import Path
from typing import Any, Iterator

import pytest
import yaml
from dagster import AssetKey, materialize
from dagster_dbt import DbtCliResource

from orchestrate.assets.extract import extractor_assets
from orchestrate.assets.transform import dbt_models
from orchestrate.project import DBT_DIR, REPO_ROOT, dbt_project, warehouse_path

LANDING_KEYS = {key for a in extractor_assets for key in a.keys}


@pytest.fixture(scope="module")
def graph() -> Any:
    from orchestrate.definitions import defs

    return defs.resolve_asset_graph()


def test_every_dbt_source_is_an_extractor_asset(graph: Any) -> None:
    dbt_keys = set(dbt_models.keys)
    upstream = {p for k in dbt_keys for p in graph.get(k).parent_keys} - dbt_keys

    assert upstream == LANDING_KEYS
    # No stub assets: every key in the graph is something Dagster can build.
    assert all(graph.get(k).is_materializable for k in graph.get_all_asset_keys())


def test_landing_assets_feed_the_models_that_read_them(graph: Any) -> None:
    readers = {
        k.to_user_string(): sorted(p.to_user_string() for p in graph.get(k).parent_keys)
        for k in dbt_models.keys
        if graph.get(k).parent_keys & LANDING_KEYS
    }

    assert readers == {
        "int_providers__history": ["landing/nppes"],
        "staging/stg_app__patient_events": ["landing/app_postgres_patient_events"],
        "staging/stg_app__patients": ["landing/app_postgres_patients"],
        "staging/stg_cms__part_d_claims": ["landing/cms_part_d"],
        "staging/stg_nppes__providers": ["landing/nppes"],
    }


def test_layers_are_groups(graph: Any) -> None:
    groups = Counter(graph.get(k).group_name for k in graph.get_all_asset_keys())

    assert groups == {
        "landing": 4,
        "staging": 4,
        "intermediate": 1,
        "marts": 7,
        "seeds": 2,
    }


def test_attached_dbt_tests_are_asset_checks(graph: Any) -> None:
    manifest = json.loads(dbt_project.manifest_path.read_text())
    built = {
        uid
        for uid, node in manifest["nodes"].items()
        if node["resource_type"] in ("model", "seed")
        and node["config"]["materialized"] != "ephemeral"
    }
    attached = {
        node["name"]
        for node in manifest["nodes"].values()
        if node["resource_type"] == "test" and node.get("attached_node") in built
    }
    checks = {key.name for key in graph.asset_check_keys}

    assert attached
    assert attached <= checks


seen: list[tuple[list[str], str | None]] = []


class Invocation:
    def stream(self) -> Iterator[Any]:
        return iter(())


class RecordingDbt(DbtCliResource):
    """Records the warehouse path the dbt process would inherit."""

    def cli(self, args: Any, **kwargs: Any) -> Any:  # type: ignore[override]
        seen.append((list(args), os.environ.get("DBT_DUCKDB_PATH")))
        return Invocation()


def test_dbt_runs_against_the_repo_warehouse(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DBT_DUCKDB_PATH", raising=False)
    seen.clear()

    result = materialize(
        [dbt_models],
        resources={"dbt": RecordingDbt(project_dir=dbt_project)},
        selection=[AssetKey(["seeds", "drug_vocabulary"])],
    )

    assert result.success
    assert seen == [(["build"], str(REPO_ROOT / "data" / "warehouse.duckdb"))]
    # Set for the dbt process only; the Dagster process is left as it was.
    assert "DBT_DUCKDB_PATH" not in os.environ


def test_warehouse_path_is_read_from_the_repo_root(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("DBT_DUCKDB_PATH", "data/other.duckdb")
    assert warehouse_path() == REPO_ROOT / "data" / "other.duckdb"

    monkeypatch.setenv("DBT_DUCKDB_PATH", str(tmp_path / "w.duckdb"))
    assert warehouse_path() == tmp_path / "w.duckdb"


def test_the_dbt_project_is_the_repo_transform_dir() -> None:
    assert Path(dbt_project.project_dir) == DBT_DIR == REPO_ROOT / "transform"


def test_runs_queue_one_at_a_time() -> None:
    config = yaml.safe_load((REPO_ROOT / ".dagster_home" / "dagster.yaml").read_text())

    assert config["concurrency"]["runs"]["max_concurrent_runs"] == 1
