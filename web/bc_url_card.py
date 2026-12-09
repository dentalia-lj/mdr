"""Today's "Business Central fields" card (2026-12-08).

Items the last applied sync from Business Central saw holding a link that is
not their own: a card copied from a similar item, which keeps the original's
link and DoC/CE flags. The sync queues a reset push for each one
(`ingest.run`, `bc.push` with `reset`); this card shows where each stands, and
its button sends the reset now. Reads only, like every Today card.

A row stays until a later sync stops seeing the item: the anomaly ledger keeps
the row, so the card dates it against the last applied sync. Only a queued
reset reads as queued: a drift or bulk push sends what the ledger diff says,
which may not include the link.
Mockup: `docs/superpowers/specs/2026-12-08-bc-fields-today-card-mockup.html`.
"""
from __future__ import annotations

import datetime as dt
from urllib.parse import unquote, urlsplit

from app import bc_fields
from app.handlers.bc_push import HOLDINGS_FOR_MANY_SQL

#: The last applied catalogue sync, whatever its source: invariant 11, no
#: screen depends on which adapter ran. A file import reads no links, so after
#: one the card is empty until the next sync from the BC API reads them again.
_LAST_SYNC_SQL = """
SELECT max(claimed_at) AS t FROM job
 WHERE type = 'ingest.run' AND status = 'done'
   AND coalesce((payload->>'dry_run')::boolean, false) = false
"""

_ROWS_SQL = """
SELECT a.subject AS item_ref, a.detail, a.last_seen, m.name
  FROM data_anomaly a
  LEFT JOIN item_mirror m ON m.item_ref = a.subject
 WHERE a.kind = 'bc_url_foreign' AND a.last_seen >= %s
 ORDER BY a.subject
"""

_NAMES_SQL = "SELECT item_ref, name FROM item_mirror WHERE item_ref = ANY(%s)"

#: The last link write per item, accepted or not.
_LAST_PUSH_SQL = """
SELECT DISTINCT ON (item_ref) item_ref, http_status, pushed_at
  FROM bc_push_log
 WHERE item_ref = ANY(%s) AND field = 'pteWarehouseURL'
 ORDER BY item_ref, pushed_at DESC, id DESC
"""

_QUEUED_SQL = """
SELECT DISTINCT r.ref AS item_ref
  FROM job j, jsonb_array_elements_text(j.payload->'item_refs') AS r(ref)
 WHERE j.type = 'bc.push' AND j.status IN ('pending', 'running', 'failed')
   AND r.ref = ANY(%s)
   AND coalesce((j.payload->>'reset')::boolean, false)
"""


def _points_at(url: str) -> str:
    """The item number a link of ours names, or the link itself if not ours."""
    path = urlsplit(url).path
    if "/item/" in path:
        return unquote(path.rsplit("/item/", 1)[1])
    return url


def find(conn) -> dict:
    since = conn.execute(_LAST_SYNC_SQL).fetchone()["t"]
    if since is None:
        return {"rows": [], "synced": None}
    found = conn.execute(_ROWS_SQL, (since,)).fetchall()
    if not found:
        return {"rows": [], "synced": since}
    refs = [r["item_ref"] for r in found]
    targets = [_points_at((r["detail"] or {}).get("url") or "") for r in found]
    names = {r["item_ref"]: r["name"] for r in
             conn.execute(_NAMES_SQL, (targets,)).fetchall()}
    holdings: dict[str, list] = {ref: [] for ref in refs}
    for h in conn.execute(HOLDINGS_FOR_MANY_SQL, (refs,)).fetchall():
        holdings[h["item_ref"]].append(h)
    pushes = {p["item_ref"]: p for p in conn.execute(_LAST_PUSH_SQL, (refs,)).fetchall()}
    queued = {q["item_ref"] for q in conn.execute(_QUEUED_SQL, (refs,)).fetchall()}
    today = dt.date.today()

    rows = []
    for r, target in zip(found, targets):
        ref, detail = r["item_ref"], r["detail"] or {}
        push = pushes.get(ref)
        if push is not None and push["pushed_at"] >= r["last_seen"]:
            ok = 200 <= (push["http_status"] or 0) < 300
            status, when, code = ("sent" if ok else "refused"), push["pushed_at"], push["http_status"]
        elif ref in queued:
            status, when, code = "queued", None, None
        else:
            status, when, code = "not_sent", None, None
        held = holdings[ref]
        rows.append({
            "item_ref": ref, "name": r["name"],
            "points_at": target, "points_at_name": names.get(target),
            "bc_doc": detail.get("doc"), "bc_ce": detail.get("ce"),
            "our_doc": bc_fields.valid_doc(held, today=today),
            "our_ce": bc_fields.valid_ce(held, today=today),
            "links": len(held),
            "status": status, "when": when, "code": code,
        })
    return {"rows": rows, "synced": since}
