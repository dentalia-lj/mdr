"""The cron that stops Business Central drifting to a stale `true`.

Nothing about these fields is stable: a document expires with no one touching
it, a certificate is suspended, a link is retracted, a gate decision lands. A
push-on-demand-only design would leave BC holding whatever was true the day
somebody last pressed the button -- and 86 production documents were already
past expiry on 2026-09-04.

Selection is by difference: every linked item is compared each day (expiry
moves with time alone, so none can be skipped) and only the ones with
something to send are queued, longest-waiting first, up to the cap.
"""

from __future__ import annotations

import datetime as dt
import uuid

import pytest

from app.scheduler import _tick_bc_push_drift

NOW = dt.datetime(2026, 9, 7, 3, 0, tzinfo=dt.timezone.utc)


@pytest.fixture
def processed_item(conn):
    def _seed(*, pushed_minutes_ago: int | None = None):
        suffix = uuid.uuid4().hex[:12]
        item_ref = f"DR-{suffix}"
        conn.execute(
            "INSERT INTO item_mirror (item_ref, name, manufacturer_raw, mfr_ref, "
            "md_flag, catalogue, updated_at) "
            "VALUES (%s,'W','t',%s,TRUE,'LJ',now())", (item_ref, f"R-{suffix}"))
        doc_id = conn.execute(
            "INSERT INTO document (type, regulation, validity_from, validity_to, "
            "status, content_hash, archive_url, coverage_scope) "
            "VALUES ('DoC','MDR','2022-01-01','2031-01-01','production',%s,"
            "'/a.pdf','group') RETURNING doc_id", (f"h-{suffix}",)).fetchone()["doc_id"]
        conn.execute(
            "INSERT INTO item_document (item_ref, doc_id, match_basis, status) "
            "VALUES (%s,%s,'ref-list','production')", (item_ref, doc_id))
        if pushed_minutes_ago is not None:
            conn.execute(
                "INSERT INTO bc_push_log (item_ref, field, new_value, http_status, "
                "pushed_at) VALUES (%s,'pteWarehouseURL','u',204,%s)",
                (item_ref, NOW - dt.timedelta(minutes=pushed_minutes_ago)))
        return item_ref

    return _seed


def _enqueued(conn):
    return [r["payload"]["item_refs"] for r in conn.execute(
        "SELECT payload FROM job WHERE type='bc.push' ORDER BY id").fetchall()]


def test_it_enqueues_nothing_while_writing_is_off(conn, processed_item):
    """The gate is one flag, and it stops the work being CREATED as well as
    sent -- a queue full of withheld pushes is noise, not safety."""
    processed_item()

    result = _tick_bc_push_drift(conn, enabled=False, batch=200, cap=1000, now=NOW)

    assert result["enqueued"] == 0
    assert _enqueued(conn) == []


def test_an_item_never_pushed_goes_first(conn, processed_item):
    never = processed_item()
    recent = processed_item(pushed_minutes_ago=1)

    _tick_bc_push_drift(conn, enabled=True, batch=200, cap=1, now=NOW)

    assert _enqueued(conn) == [[never]]
    assert recent not in _enqueued(conn)[0]


def test_the_oldest_push_comes_round_before_a_newer_one(conn, processed_item):
    old = processed_item(pushed_minutes_ago=10_000)
    processed_item(pushed_minutes_ago=5)

    _tick_bc_push_drift(conn, enabled=True, batch=200, cap=1, now=NOW)

    assert _enqueued(conn) == [[old]]


def test_the_cap_bounds_one_run(conn, processed_item):
    """A catalogue's worth of differences must not become one run."""
    for _ in range(3):
        processed_item()

    result = _tick_bc_push_drift(conn, enabled=True, batch=200, cap=2, now=NOW)

    assert result["enqueued"] == 2


def test_a_run_is_split_into_batches(conn, processed_item):
    for _ in range(3):
        processed_item()

    _tick_bc_push_drift(conn, enabled=True, batch=2, cap=3, now=NOW)

    assert [len(b) for b in _enqueued(conn)] == [2, 1]


def test_an_unprocessed_item_is_never_selected(conn):
    """`bc.push` would skip it anyway; selecting it would spend the cap on
    items that can produce no write."""
    conn.execute(
        "INSERT INTO item_mirror (item_ref, name, manufacturer_raw, mfr_ref, "
        "md_flag, catalogue, updated_at) "
        "VALUES ('DR-BARE','W','t','R',TRUE,'LJ',now())")

    result = _tick_bc_push_drift(conn, enabled=True, batch=200, cap=10, now=NOW)

    assert result["enqueued"] == 0


def test_running_twice_does_not_double_enqueue(conn, processed_item):
    """Same day, same batch: the dedupe key is what stops a second tick piling
    a duplicate push onto an item already waiting."""
    processed_item()

    _tick_bc_push_drift(conn, enabled=True, batch=200, cap=10, now=NOW)
    _tick_bc_push_drift(conn, enabled=True, batch=200, cap=10, now=NOW)

    assert len(_enqueued(conn)) == 1


@pytest.mark.parametrize("write, drift, expect", [
    ("false", "false", 0),
    ("true", "false", 0),
    ("false", "true", 0),
    ("true", "true", 1),
])
def test_the_live_cron_needs_writes_and_its_own_switch(conn, processed_item,
                                                       monkeypatch, write, drift,
                                                       expect):
    """Writes can be on for the item button and the bulk apply while the cron
    stays off: with an empty ledger every item is "changed", so turning writes
    on would otherwise start filling BC at `BC_DRIFT_CAP` items an hour before
    the first bulk run had been checked (Denis, 2026-09-24)."""
    from app.config import load_config
    from app.handlers import scheduler_tick

    processed_item()
    monkeypatch.setenv("BC_WRITE_ENABLED", write)
    monkeypatch.setenv("SCHEDULER_BC_PUSH_DRIFT_ENABLED", drift)

    result = scheduler_tick.CRONS["bc.push-drift"](conn, load_config(), NOW)

    assert (result["enqueued"] > 0) == bool(expect)


def _finish_all(conn):
    conn.execute("UPDATE job SET status='done', finished_at=now() WHERE type='bc.push'")


def test_a_day_runs_once_even_after_its_jobs_finish(conn, processed_item):
    """The cron asks every hour. The queue's dedupe only holds while a job is
    active, so without the day recorded in `scheduler_run` the second poll
    after the day's run finished queued the whole run again -- hourly, not
    daily, and every item BC refused was re-sent each time (Denis, 2026-10-06:
    once a day, especially when something is failing)."""
    processed_item()

    _tick_bc_push_drift(conn, enabled=True, batch=200, cap=10, now=NOW)
    _finish_all(conn)
    later = _tick_bc_push_drift(conn, enabled=True, batch=200, cap=10,
                                now=NOW + dt.timedelta(hours=5))

    assert len(_enqueued(conn)) == 1
    assert later["enqueued"] == 0


def test_the_next_day_runs_again(conn, processed_item):
    processed_item()

    _tick_bc_push_drift(conn, enabled=True, batch=200, cap=10, now=NOW)
    _finish_all(conn)
    _tick_bc_push_drift(conn, enabled=True, batch=200, cap=10,
                        now=NOW + dt.timedelta(days=1))

    assert len(_enqueued(conn)) == 2


def test_a_switched_off_day_is_not_spent(conn, processed_item):
    """Off must not record the day: switching the cron on in the afternoon
    still gets that day's run."""
    processed_item()

    _tick_bc_push_drift(conn, enabled=False, batch=200, cap=10, now=NOW)
    _tick_bc_push_drift(conn, enabled=True, batch=200, cap=10,
                        now=NOW + dt.timedelta(hours=8))

    assert len(_enqueued(conn)) == 1


# --------------------------------------------------------------------------- #
# Selection is by difference, not by age (2026-12-01).
#
# `bc.push` writes a ledger row only when it PATCHes, so an item whose values
# already match BC never gets a newer `pushed_at`. A window ordered by the
# oldest push therefore picked the same unchanged items every day, and a
# change on any item outside that window never reached BC.
# --------------------------------------------------------------------------- #

def _record_current_values(conn, item_ref, *, minutes_ago):
    """Ledger rows equal to what `bc.push` would send today: BC already agrees."""
    from datetime import date

    from app import bc_fields
    from app.config import load_config
    from app.handlers.bc_push import _HOLDINGS_SQL

    cfg = load_config()
    holdings = conn.execute(_HOLDINGS_SQL, (item_ref,)).fetchall()
    fields = bc_fields.fields_for(
        item_ref, holdings, processed=True, today=date.today(),
        base_url=cfg.web.public_base_url, link_key=cfg.web.bc_link_key)
    for field, value in fields.items():
        wire = "true" if value is True else "false" if value is False else str(value)
        conn.execute(
            "INSERT INTO bc_push_log (item_ref, field, new_value, http_status, "
            "pushed_at) VALUES (%s,%s,%s,204,%s)",
            (item_ref, field, wire, NOW - dt.timedelta(minutes=minutes_ago)))


def test_an_item_already_matching_bc_is_not_selected(conn, processed_item):
    """Nothing to write means nothing to queue."""
    item = processed_item()
    _record_current_values(conn, item, minutes_ago=10_000)

    result = _tick_bc_push_drift(conn, enabled=True, batch=200, cap=10, now=NOW)

    assert result["enqueued"] == 0
    assert _enqueued(conn) == []


def test_a_changed_item_is_selected_ahead_of_an_older_unchanged_one(conn, processed_item):
    """The bug: with cap 1 the old window picked the unchanged item with the
    oldest push, every day, and the changed one never came round."""
    stale_but_same = processed_item()
    _record_current_values(conn, stale_but_same, minutes_ago=50_000)
    changed = processed_item(pushed_minutes_ago=5)

    _tick_bc_push_drift(conn, enabled=True, batch=200, cap=1, now=NOW)

    assert _enqueued(conn) == [[changed]]


def test_an_expiry_reaches_bc_with_no_row_touched(conn, processed_item):
    """A declaration lapsing by the calendar is a change, though no row moved."""
    item = processed_item()
    _record_current_values(conn, item, minutes_ago=10_000)
    conn.execute(
        "UPDATE document SET validity_to = '2020-01-01' WHERE doc_id = "
        "(SELECT doc_id FROM item_document WHERE item_ref = %s)", (item,))

    _tick_bc_push_drift(conn, enabled=True, batch=200, cap=10, now=NOW)

    assert _enqueued(conn) == [[item]]


def test_an_item_pushed_today_waits_for_tomorrow(conn, processed_item):
    """The once-a-day rule: `bc.push` would skip it, so it must not spend the cap."""
    item = processed_item()
    conn.execute(
        "INSERT INTO bc_push_log (item_ref, field, new_value, http_status, pushed_at) "
        "VALUES (%s,'pteWarehouseURL','stale',500,now())", (item,))

    result = _tick_bc_push_drift(conn, enabled=True, batch=200, cap=10, now=NOW)

    assert result["enqueued"] == 0


# --------------------------------------------------------------------------- #
# An item BC answered 404 for is not in BC (2026-12-14).
#
# C601 was renumbered to C601001 in BC. Its ledger never held a 2xx, so every
# value looked changed and the cron sent it nightly for a 404, with no end.
# The last answer decides: a 404 last keeps it out; any later answer -- an
# item-page click BC accepted -- brings it back.
# --------------------------------------------------------------------------- #

def _answered(conn, item_ref, status, *, minutes_ago):
    conn.execute(
        "INSERT INTO bc_push_log (item_ref, field, new_value, http_status, "
        "pushed_at) VALUES (%s,'pteWarehouseURL','u',%s,%s)",
        (item_ref, status, NOW - dt.timedelta(minutes=minutes_ago)))


def test_an_item_bc_last_answered_404_for_is_not_selected(conn, processed_item):
    gone = processed_item()
    _answered(conn, gone, 404, minutes_ago=10_000)
    kept = processed_item()

    _tick_bc_push_drift(conn, enabled=True, batch=200, cap=10, now=NOW)

    assert _enqueued(conn) == [[kept]]


def test_an_item_bc_accepted_after_a_404_is_selected_again(conn, processed_item):
    back = processed_item()
    _answered(conn, back, 404, minutes_ago=10_000)
    _answered(conn, back, 204, minutes_ago=5_000)

    _tick_bc_push_drift(conn, enabled=True, batch=200, cap=10, now=NOW)

    assert _enqueued(conn) == [[back]]
