"""Fail when a dbt model or seed, or one of its columns, has no description.

Gate G3 asks for a description on every model and column. This makes that
checkable, so it stays true after the gate. It reads the two artifacts
`dbt docs generate` writes: manifest.json for what the YAML documents, and
catalog.json for the columns each relation actually has in the warehouse.
That second source also catches the opposite drift, a documented column
the model no longer produces.

Ephemeral models have no relation, so no catalog entry: their YAML is the
only column list, and only its descriptions are checked. Missing artifacts
are an error, not a pass (ADR-010).

Usage, from the repo root after `dbt build` and `dbt docs generate`:
    uv run python scripts/check_dbt_docs.py [target_dir]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

PROJECT = "pah_platform"
CHECKED_TYPES = ("model", "seed")


def load(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise SystemExit(f"{path} not found: run dbt docs generate first")
    data: dict[str, Any] = json.loads(path.read_text())
    return data


def problems_for(
    unique_id: str, node: dict[str, Any], catalog: dict[str, Any]
) -> tuple[list[str], int]:
    name = node["name"]
    found: list[str] = []
    if not node["description"].strip():
        found.append(f"{name}: no description")

    documented = {
        column.lower(): bool(spec["description"].strip())
        for column, spec in node["columns"].items()
    }
    if node["config"]["materialized"] == "ephemeral":
        produced = set(documented)
    else:
        entry = catalog["nodes"].get(unique_id)
        if entry is None:
            return found + [f"{name}: not in catalog.json; build it first"], 0
        produced = {column.lower() for column in entry["columns"]}
        for column in sorted(set(documented) - produced):
            found.append(f"{name}.{column}: documented but not produced")

    for column in sorted(produced):
        if not documented.get(column):
            found.append(f"{name}.{column}: no description")
    return found, len(produced)


def main() -> int:
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("transform/target")
    manifest = load(target / "manifest.json")
    catalog = load(target / "catalog.json")

    problems: list[str] = []
    nodes = columns = 0
    for unique_id, node in sorted(manifest["nodes"].items()):
        if node["resource_type"] not in CHECKED_TYPES:
            continue
        if node["package_name"] != PROJECT:
            continue
        found, checked = problems_for(unique_id, node, catalog)
        problems += found
        nodes += 1
        columns += checked

    for problem in problems:
        print(problem)
    noun = "problem" if len(problems) == 1 else "problems"
    print(f"{nodes} models and seeds, {columns} columns: {len(problems)} {noun}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
