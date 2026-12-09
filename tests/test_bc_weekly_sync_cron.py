"""The weekly catalogue sync from Business Central, run by the queue.

It enqueues exactly what a person ran by hand from 2026-10-05 on: one
`ingest.run` reading BC's whole item list. That run finds copied and empty
links and unknown manufacturer codes by itself; this cron only starts it.
"""

from __future__ import annotations

import datetime as dt

from app.scheduler import _tick_ingest_bc_weekly

MONDAY = dt.datetime(2026, 12, 14, 1, 0, tzinfo=dt.timezone.utc)
BASE = "https://bc.example/ODataV4/Company('X')"


def _jobs(conn):
    return conn.execute(
        "SELECT payload, dedupe_key, priority::text AS priority FROM job "
        " WHERE type='ingest.run' ORDER BY id").fetchall()


def test_switched_off_it_enqueues_nothing(conn):
    out = _tick_ingest_bc_weekly(conn, enabled=False, base_url=BASE,
                                 catalogue="LJ", now=MONDAY)

    assert out["fired"] is False
    assert _jobs(conn) == []


def test_without_a_bc_address_it_enqueues_nothing_and_says_why(conn):
    out = _tick_ingest_bc_weekly(conn, enabled=True, base_url="",
                                 catalogue="LJ", now=MONDAY)

    assert out == {"fired": False, "reason": "BC_BASE_URL is empty"}
    assert _jobs(conn) == []


def test_it_enqueues_the_manual_run_once_a_week(conn):
    out = _tick_ingest_bc_weekly(conn, enabled=True, base_url=BASE + "/",
                                 catalogue="LJ", now=MONDAY)

    assert out["fired"] is True
    [job] = _jobs(conn)
    assert job["payload"] == {"source": "bc_odata", "catalogue": "LJ",
                              "ref": f"{BASE}/allitems"}
    assert job["dedupe_key"] == "ingest.run:sched:LJ:bc:2026-W51"
    assert job["priority"] == "delta"

    # A later poll the same ISO week, after that job finished, is a no-op.
    conn.execute("UPDATE job SET status='done' WHERE type='ingest.run'")
    again = _tick_ingest_bc_weekly(conn, enabled=True, base_url=BASE,
                                   catalogue="LJ", now=MONDAY + dt.timedelta(days=3))
    assert again["fired"] is False
    assert len(_jobs(conn)) == 1


def test_the_next_week_fires_again(conn):
    _tick_ingest_bc_weekly(conn, enabled=True, base_url=BASE, catalogue="LJ",
                           now=MONDAY)
    conn.execute("UPDATE job SET status='done' WHERE type='ingest.run'")
    out = _tick_ingest_bc_weekly(conn, enabled=True, base_url=BASE, catalogue="LJ",
                                 now=MONDAY + dt.timedelta(days=7))

    assert out["fired"] is True
    assert len(_jobs(conn)) == 2


def test_switching_on_mid_week_runs_that_week(conn):
    """A switched-off poll records nothing, like the drift cron."""
    wednesday = MONDAY + dt.timedelta(days=2)
    _tick_ingest_bc_weekly(conn, enabled=False, base_url=BASE, catalogue="LJ",
                           now=MONDAY)
    out = _tick_ingest_bc_weekly(conn, enabled=True, base_url=BASE, catalogue="LJ",
                                 now=wednesday)

    assert out["fired"] is True
