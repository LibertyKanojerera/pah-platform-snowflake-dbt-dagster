"""extract_window's argument checks, which run before any connection.

The extraction itself needs Postgres: tests/integration/test_postgres_window.py.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import pytest

from ingest.sources import app_postgres
from ingest.sources.app_postgres import TABLES, extract_window
from tests.conftest import MemoryRunLog

EVENTS = next(t for t in TABLES if t.name == "patient_events")
DAY = datetime(2021, 3, 2, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def no_database(monkeypatch: pytest.MonkeyPatch) -> None:
    def connect(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("connected before checking the window")

    monkeypatch.setattr(app_postgres.psycopg, "connect", connect)


def test_naive_bounds_are_refused() -> None:
    runlog = MemoryRunLog()
    with pytest.raises(ValueError, match="timezone-aware"):
        extract_window(
            EVENTS,
            DAY.replace(tzinfo=None),
            DAY + timedelta(days=1),
            "w",
            runlog=runlog,
        )
    assert runlog.rows == []


def test_an_empty_or_reversed_window_is_refused() -> None:
    runlog = MemoryRunLog()
    for end in (DAY, DAY - timedelta(days=1)):
        with pytest.raises(ValueError, match="empty window"):
            extract_window(EVENTS, DAY, end, "w", runlog=runlog)
    assert runlog.rows == []
