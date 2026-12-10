"""Reading `item_suggestion` and the `suggest.items` job for one document
(docs/decisions.md, 2026-12-09).

Kept apart from `app.handlers.suggest_items` and `app.suggest_items` because
both import PyMuPDF at module top, and the web image installs `.[web]` without
it: the Review panel reads through this module and nothing else. Plain SQL,
no PDF or model library, ever (tests/test_web_suggest.py guards it).
"""

from __future__ import annotations

#: The job's queue tag, and its dedupe key prefix: one active reading per
#: document (invariant 8), a finished one allows the next.
JOB_TYPE = "suggest.items"


def dedupe_key(doc_id: int) -> str:
    return f"suggest:{doc_id}"


def latest_suggestion(conn, doc_id: int) -> dict | None:
    """The newest `item_suggestion` row for the document, `items` as the jsonb
    list, or None when it was never read."""
    row = conn.execute(
        "SELECT id, doc_id, job_id, asked_by, asked_at, model_id, outcome, covers, items, "
        "       shortlist_size, dropped, usage "
        "FROM item_suggestion WHERE doc_id = %s ORDER BY id DESC LIMIT 1",
        (doc_id,),
    ).fetchone()
    return dict(row) if row else None


def latest_job(conn, doc_id: int) -> dict | None:
    """The newest `suggest.items` job for the document (id, status as text,
    created_at), or None when the button was never pressed."""
    return conn.execute(
        "SELECT id, status::text AS status, created_at FROM job "
        "WHERE type = %s::job_type AND dedupe_key = %s ORDER BY id DESC LIMIT 1",
        (JOB_TYPE, dedupe_key(doc_id)),
    ).fetchone()


def newer_than(job: dict, row: dict | None) -> bool:
    """Whether `job` was asked for after `row` was written: by job id when the
    row names the job that wrote it, else by time."""
    if row is None:
        return True
    if row.get("job_id") is not None:
        return job["id"] > row["job_id"]
    return job["created_at"] > row["asked_at"]
