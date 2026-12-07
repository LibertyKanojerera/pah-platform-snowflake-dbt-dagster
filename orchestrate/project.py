"""Paths anchored at the repo root, and the dbt project.

Nothing here depends on the working directory. That matters for dbt:
dagster-dbt runs it with transform/ as its working directory, while the
profile's warehouse path is written relative to the repo root, where every
other dbt command in this project runs. Left alone, a Dagster run would open
transform/data/warehouse.duckdb, a new and empty file, and build there.
"""

from __future__ import annotations

import os
from pathlib import Path

from dagster_dbt import DbtProject

REPO_ROOT = Path(__file__).resolve().parents[1]
DBT_DIR = REPO_ROOT / "transform"


def warehouse_path() -> Path:
    """The warehouse file, as the dbt profile names it, made absolute.

    DBT_DUCKDB_PATH overrides the default as it does for dbt; a relative
    value is read from the repo root, as the profile reads it.
    """
    path = Path(os.environ.get("DBT_DUCKDB_PATH", "data/warehouse.duckdb"))
    return path if path.is_absolute() else REPO_ROOT / path


# Packages change only through a deliberate `dbt deps` and a commit of their
# own (ADR-009), so preparing the project parses it and installs nothing.
dbt_project = DbtProject(
    project_dir=DBT_DIR,
    profiles_dir=DBT_DIR,
    install_deps=False,
)
