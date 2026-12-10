"""Job types that are retired but cannot leave the enum.

Postgres cannot drop an enum value, so a retired tag stays in `job_type` and
`tests/test_runner.py` holds every tag to a real handler. Nothing enqueues a
retired tag. If one is ever claimed anyway, it is finished with a note and
does nothing; raising would only dead-letter it and page someone.

`suggest.items`: retired 2026-12-10 (docs/decisions.md). Migration 075 added
it; its table `item_suggestion` (076) is left empty and unread.
"""
from __future__ import annotations

import logging

from app.handlers import register

log = logging.getLogger(__name__)

RETIRED = ("suggest.items",)


def handle_retired(conn, job: dict) -> dict:
    log.warning("job %s of retired type %s claimed; nothing done", job.get("id"), job.get("type"))
    return {"retired": True, "note": f"{job.get('type')} is retired; nothing done"}


for _tag in RETIRED:
    register(_tag, handle_retired)
