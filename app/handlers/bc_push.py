"""`bc.push` — write three compliance fields into Business Central.

The stage. The rule it applies is `app/bc_fields.py`, which has no connection
and no HTTP and is tested on its own; this module reads the registry, diffs
against what we last sent, and PATCHes only the difference.

Leaf stage: it emits nothing and writes no registry table. `bc_push_log`
(migration 063) is its only write, and doubles as the diff source so BC is
never read back to discover what we last told it.

Design: `docs/superpowers/specs/2026-09-07-bc-writeback-design.md`.
"""

from __future__ import annotations

from datetime import date

from app import bc_fields
from app.config import load_config
from app.currency import DOC_STATUS_FOR_ITEM
from app.handlers import register
from app.results import Result

#: Every holding the rule needs, for one item. `document_effective_expiry`
#: supplies the basis, which is what decides whether a passed date falsifies.
#:
#: The EUDAMED certificate status is read the way `certificate_drift` reads it
#: (migrations 043/058): only under a trusted SRN of the item's manufacturer,
#: against the base number with the `R2` / `Rev. 2` suffix stripped exactly as
#: `held_certificate` strips it, and only the latest revision. It used to be
#: joined on the printed number alone, so any company's certificate with a
#: colliding number could falsify `pteValidCECertificate` (doc 443 on the live
#: registry matched Guilin Woodpecker's), and two revisions returned two rows,
#: letting an older `issued` row outvote a newer withdrawal.
#:
#: **The body is shared, and that is the point.** `web/bc_push_view.py`'s bulk
#: preview asks this same question for a page of items, and until 2026-09-14 it
#: asked it with its own unscoped join — so the page an operator reads before
#: pressing Apply could disagree with the job that writes. Measured that day: 55
#: of the 123 production documents carrying a certificate number matched a
#: FOREIGN actor on the bare number, touching 640 production-linked items. Two
#: queries for one rule is how that happened; there is one now, and the WHERE
#: clause is all a caller adds.
_HOLDINGS_SELECT = rf"""
SELECT l.item_ref,
       d.type          AS doc_type,
       ({DOC_STATUS_FOR_ITEM}) AS doc_status,
       l.status        AS link_status,
       d.coverage_scope,
       e.expires,
       e.basis         AS expiry_basis,
       c.certificate_status
  FROM item_document l
  JOIN document d ON d.doc_id = l.doc_id
  LEFT JOIN document_effective_expiry e ON e.doc_id = d.doc_id
  LEFT JOIN LATERAL (
        SELECT ec.certificate_status
          FROM item_group_member gm
          JOIN item_group g ON g.group_id = gm.group_id
          JOIN trusted_manufacturer_srn s ON s.canonical_name = g.canonical_manufacturer
          JOIN eudamed_certificate ec
            ON ec.actor_srn = s.srn
           AND ec.certificate_number = btrim(regexp_replace(regexp_replace(
                   d.cert_number, '\s+R[0-9]+$', ''), '\s*Rev\.?\s*[0-9]+$', '', 'i'))
         WHERE gm.item_ref = l.item_ref
         ORDER BY NULLIF(regexp_replace(ec.revision_number, '\D', '', 'g'), '')::int
                  DESC NULLS LAST, ec.synced_at DESC
         LIMIT 1
  ) c ON TRUE
"""

#: One item, for the stage.
_HOLDINGS_SQL = _HOLDINGS_SELECT + " WHERE l.item_ref = %s"

#: A page of items, for the bulk preview. Same rule, one round trip.
HOLDINGS_FOR_MANY_SQL = _HOLDINGS_SELECT + " WHERE l.item_ref = ANY(%s)"


def _accepted(status) -> bool:
    """Did BC take it? Only a 2xx is a write."""
    return status is not None and 200 <= status < 300


def _last_sent(conn, item_ref: str) -> dict[str, str]:
    """What BC last ACCEPTED for this item, field by field.

    Refused attempts are kept in the ledger and excluded here on purpose. A
    rejected value that counted as sent would leave the next run's diff looking
    clean, so BC would keep a value it never took and nothing would ever
    correct it.
    """
    rows = conn.execute(
        "SELECT DISTINCT ON (field) field, new_value "
        "  FROM bc_push_log WHERE item_ref = %s "
        "   AND http_status BETWEEN 200 AND 299 "
        " ORDER BY field, pushed_at DESC, id DESC",
        (item_ref,),
    ).fetchall()
    return {r["field"]: r["new_value"] for r in rows}


#: Any attempt on this item today, accepted or refused. The once-a-day rule
#: (Denis, 2026-10-06/07): the bulk apply and the drift cron send an item at
#: most once per calendar day, so an item BC keeps refusing is retried daily
#: rather than on every bulk press or cron poll. A click on the item page
#: (`payload.manual`) is the exception, because a person asked for it now; its
#: attempt still spends the day for bulk and drift.
_PUSHED_TODAY_SQL = (
    "SELECT 1 FROM bc_push_log WHERE item_ref = %s "
    "AND pushed_at >= date_trunc('day', now()) LIMIT 1"
)


def _wire(value) -> str:
    """One field as the ledger stores it: booleans lower-case, text verbatim."""
    return "true" if value is True else "false" if value is False else str(value)


#: Every item the pipeline has reached, oldest push first and never-pushed
#: before that, so a capped caller takes the longest-waiting changes first.
# An item whose LAST answer from BC was 404 is not in BC (C601, renumbered to
# C601001, 2026-12-14): it never gets a 2xx, so every value looks changed and
# it would be sent nightly for ever. Only the last answer counts, so an
# item-page click BC accepts (manual pushes never select through here) brings
# it back.
_CANDIDATES_SQL = """
SELECT m.item_ref
  FROM item_mirror m
  JOIN item_document d ON d.item_ref = m.item_ref
  LEFT JOIN bc_push_log l ON l.item_ref = m.item_ref
 WHERE (SELECT x.http_status FROM bc_push_log x
         WHERE x.item_ref = m.item_ref
         ORDER BY x.pushed_at DESC, x.id DESC LIMIT 1) IS DISTINCT FROM 404
 GROUP BY m.item_ref
 ORDER BY max(l.pushed_at) ASC NULLS FIRST, m.item_ref
"""

_LAST_SENT_MANY_SQL = """
SELECT DISTINCT ON (item_ref, field) item_ref, field, new_value
  FROM bc_push_log
 WHERE item_ref = ANY(%s) AND http_status BETWEEN 200 AND 299
 ORDER BY item_ref, field, pushed_at DESC, id DESC
"""

_PUSHED_TODAY_MANY_SQL = """
SELECT DISTINCT item_ref
  FROM bc_push_log
 WHERE item_ref = ANY(%s) AND pushed_at >= date_trunc('day', now())
"""


def pending_changes(conn, *, today: date, base_url: str, link_key: str) -> dict:
    """Which items a push would actually write to, and what.

    The same rule `_push` applies, run over every candidate at once: values
    from `bc_fields`, compared with what BC last accepted, minus items already
    attempted today. The bulk preview and the drift cron both select with this,
    so neither can disagree with the job it queues, and the cron queues only
    items with something to send.

    Selection has to be by difference, not by age. `_push` writes a ledger row
    only when it PATCHes, so an unchanged item's last push never moves forward;
    a window ordered by the oldest push picked the same unchanged items every
    day and never reached the rest (2026-12-01).
    """
    refs = [r["item_ref"] for r in conn.execute(_CANDIDATES_SQL).fetchall()]
    counts = {"changing": 0, "unchanged": 0, "too_soon": 0}
    if not refs:
        return {"rows": [], "counts": counts}

    holdings: dict[str, list] = {ref: [] for ref in refs}
    for r in conn.execute(HOLDINGS_FOR_MANY_SQL, (refs,)).fetchall():
        holdings[r["item_ref"]].append(r)

    last: dict[str, dict[str, str]] = {}
    for r in conn.execute(_LAST_SENT_MANY_SQL, (refs,)).fetchall():
        last.setdefault(r["item_ref"], {})[r["field"]] = r["new_value"]

    pushed_today = {r["item_ref"] for r in
                    conn.execute(_PUSHED_TODAY_MANY_SQL, (refs,)).fetchall()}

    rows = []
    for ref in refs:
        fields = bc_fields.fields_for(
            ref, holdings[ref], processed=bool(holdings[ref]), today=today,
            base_url=base_url, link_key=link_key,
        )
        if fields is None:
            continue
        sent = last.get(ref, {})
        changed = {k: v for k, v in fields.items() if sent.get(k) != _wire(v)}
        if not changed:
            counts["unchanged"] += 1
            continue
        if ref in pushed_today:
            counts["too_soon"] += 1
            continue
        rows.append({"item_ref": ref, "changed": changed, "first_send": not sent})
    counts["changing"] = len(rows)
    return {"rows": rows, "counts": counts}


def handle_bc_push(conn, job: dict, *, client=None) -> dict:
    cfg = load_config()
    # The running handler is never given a client, so it builds one -- and only
    # when it may write: a withheld run is what the bulk preview reads, and it
    # must not cost a BC login. Lazy import: `web` imports this module for its
    # holdings query and its image has no httpx.
    owned = None
    if client is None and cfg.bc.write_enabled:
        if not cfg.bc.base_url:
            raise RuntimeError("BC_WRITE_ENABLED is on but BC_BASE_URL is empty")
        from app.adapters import bc_client

        client = owned = bc_client.BcClient(
            cfg.bc.base_url, username=cfg.bc.username, password=cfg.bc.password)
    try:
        return _push(conn, job, cfg, client)
    finally:
        if owned is not None:
            owned.close()


def _push(conn, job: dict, cfg, client) -> dict:
    today = date.today()
    r = Result()
    for key in ("seen", "sent", "unchanged", "unprocessed", "failed",
                "absent", "withheld", "would_send", "too_soon", "reset"):
        r.count(key, 0)
    once_a_day = not job["payload"].get("manual", False)
    # A reset is queued because BC was seen holding a link that is not the
    # item's own, a copied card (Denis, 2026-12-08). Two departures from the
    # ordinary rule, both only for such a job: an item with no documents is
    # written as "processed and holding nothing" (own link, DoC and CE false,
    # also what BC shows for an untouched item), and all three fields are sent
    # whatever the ledger says, because the ledger records what BC accepted and
    # BC has since been seen holding something else.
    reset = bool(job["payload"].get("reset", False))

    for item_ref in job["payload"]["item_refs"]:
        r.count("seen")
        holdings = conn.execute(_HOLDINGS_SQL, (item_ref,)).fetchall()
        fields = bc_fields.fields_for(
            item_ref,
            holdings,
            processed=bool(holdings),
            today=today,
            base_url=cfg.web.public_base_url,
            link_key=cfg.web.bc_link_key,
        )
        if fields is None and reset:
            fields = bc_fields.fields_for(
                item_ref, [], processed=True, today=today,
                base_url=cfg.web.public_base_url, link_key=cfg.web.bc_link_key,
            )
        if fields is None:
            r.count("unprocessed")
            continue

        last = _last_sent(conn, item_ref)
        if reset:
            r.count("reset")
            changed = dict(fields)
        else:
            changed = {k: v for k, v in fields.items() if last.get(k) != _wire(v)}
        if not changed:
            r.count("unchanged")
            continue

        if once_a_day and conn.execute(_PUSHED_TODAY_SQL, (item_ref,)).fetchone():
            r.count("too_soon")
            r.sample("too_soon", {"item_ref": item_ref, "fields": sorted(changed)})
            continue

        if not cfg.bc.write_enabled:
            # Off is still useful: this count is what the bulk preview reads,
            # and a withheld push writes no ledger row because nothing was sent.
            r.count("withheld")
            r.count("would_send")
            r.sample("would_send", {"item_ref": item_ref,
                                    "fields": sorted(changed)})
            continue

        # A `BcAuthRejected` here propagates and fails the job: one refused
        # login must not become one per item in the batch.
        status, body = client.patch_item(item_ref, changed)
        for field, value in changed.items():
            conn.execute(
                "INSERT INTO bc_push_log (item_ref, field, old_value, new_value, "
                "http_status, response, via_job) VALUES (%s,%s,%s,%s,%s,%s,%s)",
                (item_ref, field, last.get(field), _wire(value), status, body,
                 job.get("id")),
            )
        if _accepted(status):
            r.count("sent")
        elif status == 404:
            # `dataitems` is "a subset" (b-s.si, 2026-09-02) and nobody has said
            # of what. If it is filtered, the items we mean to write are simply
            # not on the page -- and a 404 folded into failures would hide that
            # behind retries. Counted and named separately, the first real run
            # answers a question nobody asked. Not acceptance: the ledger row
            # carries the 404 and the diff still excludes it, so the value goes
            # again if the page is ever widened.
            r.count("absent")
            r.sample("absent", {"item_ref": item_ref, "fields": sorted(changed)})
        else:
            r.count("failed")
            r.sample("refused", {"item_ref": item_ref, "http_status": status,
                                 "fields": sorted(changed)})

    return r.as_dict()


register("bc.push", handle_bc_push)
