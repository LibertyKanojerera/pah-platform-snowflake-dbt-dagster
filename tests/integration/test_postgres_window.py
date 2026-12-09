"""extract_window against the real source: the window, nothing outside it.

Requires a running Postgres. Lands into an in-memory S3 stand-in, so it needs
no AWS. Run with `pytest -m integration`.
"""

from __future__ import annotations

import io
import os
from datetime import datetime, timedelta, timezone

import psycopg
import pyarrow.parquet as pq
import pytest

from ingest.core.landing import LandingWriter
from ingest.sources.app_postgres import (
    TABLES,
    WindowNotClosed,
    _dsn,
    extract_window,
)
from tests.conftest import FakeS3, MemoryRunLog

pytestmark = pytest.mark.integration

EVENTS = next(t for t in TABLES if t.name == "patient_events")
DAY = datetime(2021, 3, 2, tzinfo=timezone.utc)
NEXT_DAY = DAY + timedelta(days=1)


@pytest.fixture(autouse=True)
def _require_credentials() -> None:
    if not os.environ.get("POSTGRES_PASSWORD") and not os.environ.get("AWS_PROFILE"):
        pytest.skip("no Postgres credentials available")


def _arrived_in_window() -> int:
    with psycopg.connect(_dsn()) as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT count(*) FROM patient_events "
            "WHERE created_at >= %s AND created_at < %s",
            (DAY, NEXT_DAY),
        )
        row = cur.fetchone()
    assert row is not None
    return int(row[0])


def _landed_rows(s3: FakeS3) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for key, body in s3.objects.items():
        if key.endswith(".parquet"):
            rows.extend(pq.read_table(io.BytesIO(body)).to_pylist())
    return rows


def test_the_window_lands_exactly_the_rows_that_arrived_in_it() -> None:
    expected = _arrived_in_window()
    assert expected > 0, "pick a window with arrivals"
    s3, runlog = FakeS3(), MemoryRunLog()

    outcome = extract_window(
        EVENTS, DAY, NEXT_DAY, LandingWriter(bucket="b", s3_client=s3), runlog=runlog
    )

    assert outcome is not None
    rows = _landed_rows(s3)
    assert len(rows) == expected
    assert all(DAY <= r["created_at"] < NEXT_DAY for r in rows)
    assert [r["status"] for r in runlog.rows] == ["success"]
    assert runlog.rows[0]["rows_written"] == expected


def test_a_second_extraction_lands_the_same_rows_as_a_new_batch() -> None:
    s3_first, s3_second = FakeS3(), FakeS3()
    first = extract_window(
        EVENTS,
        DAY,
        NEXT_DAY,
        LandingWriter(bucket="b", s3_client=s3_first),
        runlog=MemoryRunLog(),
    )
    second = extract_window(
        EVENTS,
        DAY,
        NEXT_DAY,
        LandingWriter(bucket="b", s3_client=s3_second),
        runlog=MemoryRunLog(),
    )

    assert first is not None and second is not None
    assert first[0].batch_id != second[0].batch_id
    ids = [
        sorted(r["event_id"] for r in _landed_rows(s)) for s in (s3_first, s3_second)
    ]
    assert ids[0] == ids[1]


def test_a_window_with_no_arrivals_is_no_new_rows() -> None:
    s3, runlog = FakeS3(), MemoryRunLog()
    quiet = datetime(2018, 1, 1, tzinfo=timezone.utc)

    outcome = extract_window(
        EVENTS,
        quiet,
        quiet + timedelta(days=1),
        LandingWriter(bucket="b", s3_client=s3),
        runlog=runlog,
    )

    assert outcome is None
    assert s3.objects == {}
    assert [r["status"] for r in runlog.rows] == ["no_new_rows"]


def test_an_open_window_is_refused_and_logged() -> None:
    s3, runlog = FakeS3(), MemoryRunLog()
    now = datetime.now(timezone.utc)

    with pytest.raises(WindowNotClosed):
        extract_window(
            EVENTS,
            now - timedelta(hours=1),
            now,
            LandingWriter(bucket="b", s3_client=s3),
            runlog=runlog,
        )

    assert s3.objects == {}
    assert [r["status"] for r in runlog.rows] == ["failed"]
