"""Bring BC's manufacturer list in before its items (ruling 2026-10-05).

RESOLVE files an item whose manufacturer code it does not know under the bare
code, and a group's manufacturer is never re-derived. So every BC item read
first makes the codes known: master row, manufacturer entity, alias. Called by
`ingest.run` in the same transaction as the items, so no `resolve.group` can run
before the names it needs are visible.

This is step 0 of the runbook's weekly sync, additions only. It is narrower
than `playbooks sync` on purpose: it writes the alias of a code that has none
(or only RESOLVE's own `self-seed`) and never re-points an existing one, because
a playbook that failed to load would otherwise rename its brand unattended.

Anything that needs a judgement raises `ManufacturersHeld`: nothing is written,
no item is read, and the job dead-letters with the reason, which alerts and puts
it on Failed tasks. Re-running it there after the fix is the whole recovery.
"""

from __future__ import annotations

from app import manufacturer_seed, playbooks, reconcile, vendor_master

BATCH = "bc:allmanufacturers"


class ManufacturersHeld(RuntimeError):
    """The manufacturer list needs a person before items may be read."""


# A named code RESOLVE could not resolve, or one with no manufacturer behind it:
# new in this read, or left half-done by hand (EKOM, 10204, October 2026).
_PENDING_SQL = """
SELECT v.code
  FROM vendor_master v
 WHERE v.code_source = %s AND v.name <> ''
   AND (NOT EXISTS (SELECT 1 FROM manufacturer_alias a
                     WHERE a.raw_name = v.code AND a.source <> 'self-seed')
        OR NOT EXISTS (SELECT 1 FROM manufacturer_bc_code b
                        WHERE b.code_source = v.code_source AND b.code = v.code))
"""


def sync(conn, records, *, dry_run: bool = False) -> dict:
    """Apply BC's `allmanufacturers` records. Returns the report for
    `job.result`; a dry run reports the same and writes nothing."""
    rows = vendor_master.read_odata(records)
    d = vendor_master.diff(conn, rows)
    report = {
        "seen": len(rows),
        "added": [[r.code, r.name] for r in d.added],
        "renamed": [list(t) for t in d.renamed],
        "disappeared": list(d.disappeared),
        "orphaned_groups": 0,
    }
    if dry_run:
        return report

    if d.renamed:
        detail = "; ".join(f"{c}: {old!r} is now {new!r}" for c, old, new in d.renamed)
        raise ManufacturersHeld(
            f"Business Central renamed {len(d.renamed)} manufacturer code(s): {detail}. "
            "No items were read. Check the new names, then follow the runbook "
            "(Business Central, a renamed manufacturer) and re-run this job.")
    vendor_master.apply(conn, rows, batch=BATCH)

    pending = [r["code"] for r in conn.execute(
        _PENDING_SQL, (vendor_master.DEFAULT_CODE_SOURCE,)).fetchall()]
    if not pending:
        return report

    loaded = playbooks.load_playbooks()
    try:
        # `raw={}`: identity only. Playbook bodies and contacts are the CLI
        # seed's business, and an edit made in the UI must not hold a sync.
        stats = manufacturer_seed.seed(conn, loaded=loaded, raw={})
    except playbooks.PlaybookConflict as exc:
        raise ManufacturersHeld(f"No items were read. Playbook conflict: {exc}") from exc
    if not stats.clean:
        detail = "; ".join(f"{s}: has {have}, wanted {want}"
                           for s, have, want in stats.conflicts)
        raise ManufacturersHeld(
            f"No items were read. New manufacturer code(s) {', '.join(sorted(pending))} "
            f"could not be added: {detail}")

    intended, _ = reconcile.derive_aliases(reconcile.load_vendor_master(conn), loaded)
    written = []
    for code in sorted(pending):
        if code not in intended:
            continue
        canonical, source = intended[code]
        row = conn.execute(
            "INSERT INTO manufacturer_alias (raw_name, canonical_name, source) "
            "VALUES (%s,%s,%s) ON CONFLICT (raw_name) DO UPDATE "
            "SET canonical_name = EXCLUDED.canonical_name, source = EXCLUDED.source "
            "WHERE manufacturer_alias.source = 'self-seed' RETURNING raw_name",
            (code, canonical, source)).fetchone()
        if row is not None:
            written.append(code)
    # Items that arrived before their manufacturer did. Dropping groups is a
    # person's call (`regroup`), so this only counts them.
    report["orphaned_groups"] = conn.execute(
        "SELECT count(*) AS n FROM item_group WHERE canonical_manufacturer = ANY(%s)",
        (written,)).fetchone()["n"]
    return report
