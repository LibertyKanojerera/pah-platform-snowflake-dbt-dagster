"""The ingest package's local state: checkpoints and the run log.

Both live in data/pah_local.duckdb, apart from the warehouse, because DuckDB
allows one writer per file (ADR-027). The ingest code opens that file per
write, never holding it, so it can share the file with the CLI as long as
they do not write at the same instant. The in-process executor keeps a
Dagster run's own steps from doing so (orchestrate/definitions.py).

Every run-log row a Dagster run writes carries the Dagster run id and
triggered_by 'dagster', so ingestion_log joins to the run in the UI.
"""

from __future__ import annotations

from dagster import ConfigurableResource

from ingest.core.runlog import DuckDBRunLog
from ingest.core.state import DEFAULT_DUCKDB_PATH, DuckDBStateStore

TRIGGERED_BY = "dagster"


class IngestStateResource(ConfigurableResource):
    """Checkpoint store and run log, as `pah-ingest` builds them."""

    path: str = DEFAULT_DUCKDB_PATH

    def store(self) -> DuckDBStateStore:
        return DuckDBStateStore(path=self.path)

    def runlog(self, run_id: str) -> DuckDBRunLog:
        return DuckDBRunLog(run_id=run_id, triggered_by=TRIGGERED_BY, path=self.path)
