"""ingest.run handler (S1.1, PRD §1 / handbook §1): parse -> normalize -> diff
against item_mirror -> upsert changed -> emit resolve.group per new/changed MD
item. No AI. Row anomalies + missing_mfr_ref reported on the job result, never
silent (CLAUDE.md).

Real Postgres, no mocks (CLAUDE.md). The `conn` fixture never commits, so
item_mirror writes roll back on close; a two-run test reuses one connection so
the second run sees the first's (uncommitted) mirror rows — the same visibility
the diff relies on in production.
"""

from __future__ import annotations

import dataclasses
import logging

import pandas as pd
import pytest

from app import queue
from app.config import Ingest, load_config
from app.handlers import ingest as ih
from app.workers import runner as runner_mod

# Real LJ export header row (subset the profile maps).
LJ_HEADERS = [
    "Št.", "Opis", "Dobaviteljeva št. artikla", "Opis za iskanje",
    "Šifra proizvajalca", "Razred medicinskega pripomočka",
]


def _lj(st, opis, dobav="", sifra="011", razred="RAZRED IIA", opis_isk=""):
    return {
        "Št.": st, "Opis": opis, "Dobaviteljeva št. artikla": dobav,
        "Opis za iskanje": opis_isk, "Šifra proizvajalca": sifra,
        "Razred medicinskega pripomočka": razred,
    }


def _write(path, rows):
    pd.DataFrame(rows, columns=LJ_HEADERS).to_csv(path, index=False)
    return str(path)


def _run(conn, ref, *, priority="delta", cfg=None, records=None, source="csv",
         catalogue="LJ", dry_run=False):
    payload = {"source": source, "ref": ref, "catalogue": catalogue}
    if dry_run:
        payload["dry_run"] = True
    job = {"id": 1, "payload": payload, "priority": priority}
    return ih.handle_ingest_run(conn, job, cfg=cfg, records=records)


def _run_via_runner(conn, ref, *, priority="delta", cfg=None, records=None,
                     source="csv", catalogue="LJ", dry_run=None):
    """Like _run, but drives handle_ingest_run through the real claim -> handler
    -> finish loop (app/workers/runner.py, tests/test_runner.py's run_once
    pattern) instead of calling the handler function directly. Anomalies are
    persisted by the runner's generic post-finish hook only -- ingest.run no
    longer self-records (Task 3 fix round 1) -- so a test asserting on
    data_anomaly rows must go through the runner to see them, exactly as
    production does.

    `dry_run` defaults to None (omitted from the payload, same as every
    pre-existing caller) rather than False, so this still exercises the "no
    dry_run key at all" path for csv/bc_odata callers unchanged."""
    payload = {"source": source, "ref": ref, "catalogue": catalogue}
    if dry_run is not None:
        payload["dry_run"] = dry_run
    job_id = queue.enqueue(
        conn, "ingest.run", payload,
        dedupe_key=f"ingest-test:{source}:{ref}:{catalogue}", priority=priority,
    )

    def handler(c, job):
        return ih.handle_ingest_run(c, job, cfg=cfg, records=records)

    runner_mod.run_once(conn, "test-worker", handlers={"ingest.run": handler})
    return conn.execute("SELECT result FROM job WHERE id=%s", (job_id,)).fetchone()["result"]


def _mirror(conn, item_ref):
    return conn.execute(
        "SELECT * FROM item_mirror WHERE item_ref=%s", (item_ref,)
    ).fetchone()


def _resolve_jobs(conn):
    return conn.execute(
        "SELECT payload, dedupe_key, priority FROM job WHERE type='resolve.group' ORDER BY id"
    ).fetchall()


def _cfg(**ingest_over):
    base = load_config()
    return dataclasses.replace(base, ingest=Ingest(**ingest_over))


# --------------------------------------------------------------------------- #
def test_new_md_items_upsert_and_emit_resolve(conn, tmp_path):
    ref = _write(tmp_path / "lj.csv", [
        _lj("0.900.0001", "MOTOR KL703", "09000001"),
        _lj("A2", "SCALER TIP", "V2", razred="RAZRED IR"),
    ])
    rep = _run(conn, ref, priority="delta")

    assert rep["seen"] == 2 and rep["changed"] == 2
    m = _mirror(conn, "0.900.0001")
    assert m["name"] == "MOTOR KL703" and m["mfr_ref"] == "09000001"
    assert m["md_flag"] is True and m["product_class"] == "IIa" and m["catalogue"] == "LJ"

    jobs = _resolve_jobs(conn)
    assert [j["payload"]["item_ref"] for j in jobs] == ["0.900.0001", "A2"]
    # dedupe key carries the mirror_rev; priority inherited from the ingest job.
    assert all(j["dedupe_key"] == f"resolve:{j['payload']['item_ref']}:{_mirror(conn, j['payload']['item_ref'])['mirror_rev']}"
               for j in jobs)
    assert all(j["priority"] == "delta" for j in jobs)


def test_unchanged_reingest_emits_nothing(conn, tmp_path):
    ref = _write(tmp_path / "lj.csv", [_lj("0.900.0001", "MOTOR KL703", "09000001")])
    r1 = _run(conn, ref)
    rev1 = _mirror(conn, "0.900.0001")["mirror_rev"]
    r2 = _run(conn, ref)  # same file, same content

    assert r1["changed"] == 1
    assert r2["changed"] == 0 and r2["unchanged"] == 1
    assert _mirror(conn, "0.900.0001")["mirror_rev"] == rev1  # rev NOT bumped
    assert len(_resolve_jobs(conn)) == 1  # never re-emitted


def test_changed_field_bumps_rev_and_reemits(conn, tmp_path):
    r1 = _run(conn, _write(tmp_path / "a.csv", [_lj("X1", "OLD NAME", "R1")]))
    rev1 = _mirror(conn, "X1")["mirror_rev"]
    r2 = _run(conn, _write(tmp_path / "b.csv", [_lj("X1", "NEW NAME", "R1")]))
    rev2 = _mirror(conn, "X1")["mirror_rev"]

    assert r1["changed"] == 1 and r2["changed"] == 1
    assert rev2 > rev1
    assert _mirror(conn, "X1")["name"] == "NEW NAME"
    keys = {j["dedupe_key"] for j in _resolve_jobs(conn)}
    assert keys == {f"resolve:X1:{rev1}", f"resolve:X1:{rev2}"}


def test_non_md_item_is_mirrored_counted_and_never_grouped(conn, tmp_path):
    """Natasa, 2026-11-06: the registry also holds documents for items that are
    not medical devices (CATTANI compressors, BC 087, all `NI MP`). Until then
    a new NI MP row never entered the mirror, so the item picker could not find
    it. It is mirrored now as md_flag=FALSE -- every MD-only reader filters on
    `md_flag IS TRUE` -- and still emits no resolve.group: nobody searches for
    its documents, a person links them."""
    ref = _write(tmp_path / "lj.csv", [
        _lj("MD1", "A DEVICE", "R1", razred="RAZRED IIA"),
        _lj("ND1", "A CONSUMABLE", "R2", razred="NI MP"),
    ])
    rep = _run(conn, ref)

    assert rep["changed"] == 2 and rep["non_md"] == 1
    assert rep["reclassified_non_md"] == 0
    assert _mirror(conn, "ND1")["md_flag"] is False
    assert [j["payload"]["item_ref"] for j in _resolve_jobs(conn)] == ["MD1"]


def test_a_changed_non_md_item_is_updated_not_reported_as_declassified(conn, tmp_path):
    _run(conn, _write(tmp_path / "a.csv", [_lj("ND1", "OLD NAME", "R2", razred="NI MP")]))
    r2 = _run(conn, _write(tmp_path / "b.csv", [_lj("ND1", "NEW NAME", "R2", razred="NI MP")]))

    assert _mirror(conn, "ND1")["name"] == "NEW NAME"
    assert r2["changed"] == 1 and r2["reclassified_non_md"] == 0
    assert r2["anomalies"] == [] and _resolve_jobs(conn) == []
    r3 = _run(conn, _write(tmp_path / "c.csv", [_lj("ND1", "NEW NAME", "R2", razred="NI MP")]))
    assert r3["unchanged"] == 1 and r3["changed"] == 0


def test_dry_run_does_not_mirror_a_new_non_md_item(conn, tmp_path):
    rep = _run(conn, _write(tmp_path / "a.csv", [_lj("ND1", "A CONSUMABLE", "R2", razred="NI MP")]),
               dry_run=True)
    assert rep["changed"] == 1 and _mirror(conn, "ND1") is None


def test_md_to_non_md_reclassification_corrects_the_mirror(conn, tmp_path):
    # An item first ingested as MD is mirrored md_flag=TRUE and grouped downstream.
    r1 = _run(conn, _write(tmp_path / "a.csv", [_lj("Z1", "A DEVICE", "R1", razred="RAZRED IIA")]))
    assert _mirror(conn, "Z1")["md_flag"] is True and r1["changed"] == 1

    # BC declassifies it to NI MP. Re-ingest MUST persist md_flag=FALSE — a stale
    # TRUE would let gate mfr-scope (WHERE md_flag IS TRUE) auto-write a production
    # link to a non-MD item. No NEW resolve job for a now-non-MD item.
    r2 = _run(conn, _write(tmp_path / "b.csv", [_lj("Z1", "A DEVICE", "R1", razred="NI MP")]))
    assert _mirror(conn, "Z1")["md_flag"] is False
    assert r2["non_md"] == 1 and r2["reclassified_non_md"] == 1
    assert len(_resolve_jobs(conn)) == 1  # only the original from r1, none from r2
    # ...and it reaches the ledger, not only the job's counts
    # ([results-anomaly-kinds]). Every sibling branch in this handler raises an
    # anomaly beside its count; this one only counted, so /data-quality showed
    # nothing however many items BC declassified. A count lives and dies with
    # one job result; the anomaly is the standing, keyed record that says how
    # often this has happened and to which item.
    kinds = {(a["kind"], a["subject"]) for a in r2["anomalies"]}
    assert ("reclassified_non_md", "Z1") in kinds, r2["anomalies"]


def test_md_unknown_included_when_toggle_on(conn, tmp_path):
    ref = _write(tmp_path / "lj.csv", [_lj("U1", "UNCLASSIFIED", "R1", razred="")])
    rep = _run(conn, ref, cfg=_cfg(process_md_unknown=True))

    assert rep["md_unknown"] == 1 and rep["changed"] == 1
    assert _mirror(conn, "U1") is not None and _mirror(conn, "U1")["md_flag"] is None
    assert len(_resolve_jobs(conn)) == 1


def test_md_unknown_excluded_when_toggle_off(conn, tmp_path):
    ref = _write(tmp_path / "lj.csv", [_lj("U1", "UNCLASSIFIED", "R1", razred="")])
    rep = _run(conn, ref, cfg=_cfg(process_md_unknown=False))

    assert rep["md_unknown"] == 1 and rep["changed"] == 0
    assert _mirror(conn, "U1") is None             # held out of the pipeline
    assert _resolve_jobs(conn) == []


def test_null_mfr_ref_counted_not_skipped(conn, tmp_path):
    ref = _write(tmp_path / "lj.csv", [_lj("M1", "A DEVICE", dobav="")])  # blank mfr_ref
    rep = _run(conn, ref)

    assert rep["missing_mfr_ref"] == 1 and rep["changed"] == 1   # counted, NOT dropped (C1)
    assert _mirror(conn, "M1")["mfr_ref"] is None
    assert len(_resolve_jobs(conn)) == 1


def test_missing_item_ref_is_skipped_not_silent(conn, tmp_path):
    ref = _write(tmp_path / "lj.csv", [
        _lj("", "NO KEY ITEM", "R1"),
        _lj("OK1", "GOOD ITEM", "R2"),
    ])
    rep = _run(conn, ref)

    assert rep["seen"] == 2 and rep["changed"] == 1 and rep["skipped"] == 1
    assert rep["skipped_sample"][0]["reason"] == "missing item_ref"
    assert [j["payload"]["item_ref"] for j in _resolve_jobs(conn)] == ["OK1"]


def test_missing_name_is_skipped(conn, tmp_path):
    # name is NOT NULL in item_mirror; a row with neither Opis nor Opis za iskanje
    # can't be persisted, so it's a reported skip, not a crash.
    ref = _write(tmp_path / "lj.csv", [_lj("K1", "", "R1", opis_isk="")])
    rep = _run(conn, ref)

    assert rep["skipped"] == 1 and rep["skipped_sample"][0]["reason"] == "missing name"
    assert _mirror(conn, "K1") is None


def test_report_has_full_shape(conn, tmp_path):
    rep = _run(conn, _write(tmp_path / "lj.csv", [_lj("R1", "X", "V")]))
    for k in ("seen", "changed", "unchanged", "non_md", "reclassified_non_md",
              "md_unknown", "missing_mfr_ref", "mfr_ref_prose", "skipped",
              "skipped_sample"):
        assert k in rep


def test_invariant11_csv_and_odata_persist_identically(conn, tmp_path):
    # THE handler-level invariant-11 proof: the same catalogue data via a CSV file
    # vs via injected OData records must leave item_mirror and the resolve.group
    # payloads identical (mirror_rev/timestamps excluded — provenance, and the rev
    # sequence advances monotonically across runs).
    data = [
        _lj("0.900.0001", "MOTOR KL703", "09000001"),
        _lj("ND1", "CONSUMABLE", "R2", razred="NI MP"),
        _lj("U1", "UNCLASSIFIED", "R3", razred=""),
    ]
    ref = _write(tmp_path / "lj.csv", data)
    odata = [
        {"no": "0.900.0001", "description": "MOTOR KL703", "vendorItemNo": "09000001",
         "manufacturerCode": "011", "pteMedicalDeviceClass": "RAZRED IIA",
         "pteWarehouseURL": ""},
        {"no": "ND1", "description": "CONSUMABLE", "vendorItemNo": "R2",
         "manufacturerCode": "011", "pteMedicalDeviceClass": "NI MP",
         "pteWarehouseURL": ""},
        {"no": "U1", "description": "UNCLASSIFIED", "vendorItemNo": "R3",
         "manufacturerCode": "011", "pteMedicalDeviceClass": "",
         "pteWarehouseURL": ""},
    ]

    def snapshot():
        cols = "item_ref,name,manufacturer_raw,mfr_ref,md_flag,product_class,udi,catalogue"
        mirror = conn.execute(
            f"SELECT {cols} FROM item_mirror ORDER BY item_ref"
        ).fetchall()
        resolves = [j["payload"] for j in _resolve_jobs(conn)]
        return [dict(r) for r in mirror], resolves

    r_csv = _run(conn, ref)
    mirror_csv, res_csv = snapshot()

    conn.execute("DELETE FROM job")
    conn.execute("DELETE FROM item_mirror")

    r_odata = _run(conn, "odata", source="bc_odata", records=odata)
    mirror_odata, res_odata = snapshot()

    assert mirror_csv == mirror_odata
    assert res_csv == res_odata
    assert r_csv["changed"] == r_odata["changed"]


def test_ingest_records_blank_device_class_as_an_anomaly(conn):
    records = [
        {"no": "U1", "description": "UNCLASSIFIED", "vendorItemNo": "R3",
         "manufacturerCode": "011", "pteMedicalDeviceClass": "",
         "pteWarehouseURL": ""},
        {"no": "K1", "description": "KNOWN", "vendorItemNo": "R4",
         "manufacturerCode": "011", "pteMedicalDeviceClass": "RAZRED IIA",
         "pteWarehouseURL": ""},
    ]
    result = _run_via_runner(conn, "odata", source="bc_odata", records=records)
    rows = conn.execute(
        "SELECT kind, subject FROM data_anomaly WHERE kind='md_class_blank'"
    ).fetchall()
    assert [r["subject"] for r in rows] == ["U1"]
    # job.result (migration 019) carries the same anomaly -- the runner's
    # generic hook persists it AND queue.finish persists the envelope.
    assert {"kind": "md_class_blank", "subject": "U1", "catalogue": "LJ", "detail": {}} \
        in result["anomalies"]


def test_ingest_records_prose_in_mfr_ref_as_an_anomaly(conn):
    records = [
        {"no": "P1", "description": "WIDGET", "vendorItemNo": "NE BO VEC NA ZALOGI!",
         "manufacturerCode": "011", "pteMedicalDeviceClass": "RAZRED IIA",
         "pteWarehouseURL": ""},
        {"no": "P2", "description": "BUR", "vendorItemNo": "104 H251EF 060",
         "manufacturerCode": "011", "pteMedicalDeviceClass": "RAZRED IIA",
         "pteWarehouseURL": ""},
    ]
    _run_via_runner(conn, "odata", source="bc_odata", records=records)
    rows = conn.execute(
        "SELECT subject FROM data_anomaly WHERE kind='mfr_ref_prose'"
    ).fetchall()
    assert [r["subject"] for r in rows] == ["P1"], (
        "P2 is a legitimate Komet ISO bur number containing spaces: a space or "
        "letter heuristic would destroy 652 real codes. Only '!' is safe."
    )


# --------------------------------------------------------------------------- #
# The prose scrub (2026-08-13). Flagging was never enough: the remark was still
# written to item_mirror.mfr_ref, materialized into item_group_member by RESOLVE
# and then compared against document REF codes under invariant 3.
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("value,kept", [
    # The real BC values, verbatim from the vendor-master analysis.
    ("NE BO VEČ NA ZALOGI!", False),   # x122
    ("OPERA!", False),                 # x48
    ("NI VEČ DOBAVLJIVO!", False),     # x27
    ("NI DOBAVLJIVO!!!", False),       # x26
    ("NE NAROČAJ!", False),            # x15
    ("samo po naročilu!", False),      # x11
    # Legitimate article numbers that any cleverer rule would destroy.
    ("104 H251EF 060", True),          # Komet ISO bur code: spaces are legitimate
    ("NI DOBAVLJIVO", True),           # no "!" -> not our call to make
    ("061.7310", True),
    ("645986", True),
])
def test_only_bang_values_are_scrubbed(conn, tmp_path, value, kept):
    ref = _write(tmp_path / "lj.csv", [_lj("S1", "A DEVICE", dobav=value)])
    rep = _run(conn, ref)

    stored = _mirror(conn, "S1")["mfr_ref"]
    if kept:
        assert stored == value, (
            "985 populated mfr_ref values contain a space and 652 of those are "
            "real codes: only the '!' rule is safe, nothing cleverer."
        )
        assert rep["mfr_ref_prose"] == 0
    else:
        assert stored is None, (
            "prose must be scrubbed to NULL, never to '' -- an empty string is "
            "compared as a code, a NULL means 'no article number'."
        )
        assert rep["mfr_ref_prose"] == 1
    assert rep["changed"] == 1                 # scrubbed, never skipped


def test_scrubbed_prose_is_counted_and_its_value_kept_on_the_anomaly(conn):
    """CLAUDE.md: missing mfr_ref is counted and reported, never silent. The
    original remark survives on the anomaly, so the scrub loses no evidence."""
    records = [
        {"no": "P1", "description": "WIDGET", "vendorItemNo": "NE BO VEČ NA ZALOGI!",
         "manufacturerCode": "011", "pteMedicalDeviceClass": "RAZRED IIA",
         "pteWarehouseURL": ""},
    ]
    result = _run_via_runner(conn, "odata", source="bc_odata", records=records)

    assert result["mfr_ref_prose"] == 1
    assert result["missing_mfr_ref"] == 0      # a scrub is not a blank cell
    row = conn.execute(
        "SELECT detail FROM data_anomaly WHERE kind='mfr_ref_prose' AND subject='P1'"
    ).fetchone()
    assert row["detail"] == {"value": "NE BO VEČ NA ZALOGI!"}


def test_a_prose_value_already_in_the_mirror_is_healed_on_re_ingest(conn, tmp_path):
    """The scrub reaches rows ingested before it existed: the diff sees
    prose -> NULL as a change, upserts, and re-emits resolve.group, which
    refreshes item_group_member.mfr_ref (the REF-gate comparand)."""
    conn.execute(
        # Identical to what the export normalizes to EXCEPT the prose value, so
        # the scrub is the only thing the diff can be reacting to.
        "INSERT INTO item_mirror (item_ref, name, manufacturer_raw, mfr_ref, "
        "md_flag, product_class, catalogue, updated_at) "
        "VALUES ('S9','A DEVICE','011','UKINJENO!',true,'IIa','LJ',now())"
    )
    ref = _write(tmp_path / "lj.csv", [_lj("S9", "A DEVICE", dobav="UKINJENO!")])
    rep = _run(conn, ref)

    assert rep["changed"] == 1 and rep["unchanged"] == 0
    assert _mirror(conn, "S9")["mfr_ref"] is None
    assert [j["payload"]["item_ref"] for j in _resolve_jobs(conn)] == ["S9"]


# --------------------------------------------------------------------------- #
# Task 4: dry_run and the upload source. A preview and an apply run the same
# code twice over the same spooled bytes -- see the module docstring.
# --------------------------------------------------------------------------- #
def _spool_items(conn, rows, *, filename="Artikli.csv", age_days=0):
    """Put a BC export into the import spool the way the web form does."""
    import io
    buf = io.StringIO()
    pd.DataFrame(rows, columns=LJ_HEADERS).to_csv(buf, index=False)
    return conn.execute(
        "INSERT INTO import_inbox (kind, filename, content, catalogue, created_at) "
        "VALUES ('items', %s, %s, 'LJ', now() - make_interval(days => %s)) RETURNING id",
        (filename, buf.getvalue().encode(), age_days),
    ).fetchone()["id"]


def _run_upload(conn, upload_id, *, dry_run, priority="interactive"):
    job = {"id": 1, "priority": priority, "payload": {
        "source": "upload", "ref": {"upload_id": upload_id},
        "catalogue": "LJ", "dry_run": dry_run}}
    return ih.handle_ingest_run(conn, job)


def test_dry_run_reports_the_diff_and_writes_nothing(conn):
    uid = _spool_items(conn, [_lj("A1", "Composite"), _lj("A2", "Bur")])
    before_mirror = conn.execute("SELECT count(*) c FROM item_mirror").fetchone()["c"]
    before_jobs = conn.execute("SELECT count(*) c FROM job").fetchone()["c"]

    res = _run_upload(conn, uid, dry_run=True)

    assert res["dry_run"] is True
    assert res["seen"] == 2
    assert res["changed"] == 2          # both are new against an empty mirror
    assert conn.execute("SELECT count(*) c FROM item_mirror").fetchone()["c"] == before_mirror
    assert conn.execute("SELECT count(*) c FROM job").fetchone()["c"] == before_jobs


def test_dry_run_leaves_the_spool_row_for_the_apply(conn):
    uid = _spool_items(conn, [_lj("A1", "Composite")])
    _run_upload(conn, uid, dry_run=True)
    assert conn.execute(
        "SELECT count(*) c FROM import_inbox WHERE id=%s", (uid,)).fetchone()["c"] == 1


def test_dry_run_routes_anomalies_away_from_the_standing_ledger(conn):
    """runner.py records data_anomaly whenever result["anomalies"] is non-empty.
    A preview that changed nothing must not write the ledger, or the apply
    double-counts every observation."""
    uid = _spool_items(conn, [_lj("A1", "Composite", dobav="")])   # missing mfr_ref
    res = _run_upload(conn, uid, dry_run=True)

    assert res["anomalies"] == []
    kinds = {a["kind"] for a in res["anomalies_preview"]}
    assert "mfr_ref_missing" in kinds


def test_apply_writes_the_mirror_emits_resolve_and_consumes_the_spool(conn):
    uid = _spool_items(conn, [_lj("A1", "Composite")])
    res = _run_upload(conn, uid, dry_run=False)

    assert res["dry_run"] is False
    assert res["changed"] == 1
    assert conn.execute(
        "SELECT count(*) c FROM item_mirror WHERE item_ref='A1'").fetchone()["c"] == 1
    assert conn.execute(
        "SELECT count(*) c FROM job WHERE type='resolve.group'").fetchone()["c"] == 1
    assert conn.execute(
        "SELECT count(*) c FROM import_inbox WHERE id=%s", (uid,)).fetchone()["c"] == 0


def test_apply_reports_anomalies_normally(conn):
    uid = _spool_items(conn, [_lj("A1", "Composite", dobav="")])
    res = _run_upload(conn, uid, dry_run=False)
    assert {a["kind"] for a in res["anomalies"]} >= {"mfr_ref_missing"}
    assert "anomalies_preview" not in res


def test_preview_then_apply_agree_on_an_unchanged_mirror(conn):
    """The number the operator confirmed is the number the apply produces,
    when nothing else moved in between."""
    uid = _spool_items(conn, [_lj("A1", "Composite"), _lj("A2", "Bur")])
    preview = _run_upload(conn, uid, dry_run=True)
    applied = _run_upload(conn, uid, dry_run=False)
    assert (preview["seen"], preview["changed"], preview["unchanged"]) == \
           (applied["seen"], applied["changed"], applied["unchanged"])


def test_a_delta_file_leaves_absent_items_untouched(conn):
    """An export trimmed to changed rows must not retire anything: INGEST has
    never deleted rows absent from a file, and that is what makes a delta
    upload structurally indistinguishable from a full one."""
    full = _spool_items(conn, [_lj("A1", "Composite"), _lj("A2", "Bur")])
    _run_upload(conn, full, dry_run=False)

    delta = _spool_items(conn, [_lj("A1", "Composite RENAMED")])
    res = _run_upload(conn, delta, dry_run=False)

    assert res["seen"] == 1
    assert res["changed"] == 1
    names = {r["item_ref"]: r["name"] for r in conn.execute(
        "SELECT item_ref, name FROM item_mirror").fetchall()}
    assert names == {"A1": "Composite RENAMED", "A2": "Bur"}


def test_upload_run_collects_abandoned_spool_rows(conn):
    from app import import_spool

    stale = _spool_items(conn, [_lj("OLD", "x")],
                         age_days=import_spool.SPOOL_RETENTION_DAYS + 1)
    uid = _spool_items(conn, [_lj("A1", "Composite")])
    res = _run_upload(conn, uid, dry_run=True)

    assert res["spool_gc"] == 1
    assert conn.execute(
        "SELECT count(*) c FROM import_inbox WHERE id=%s", (stale,)).fetchone()["c"] == 0


def test_a_missing_spool_row_dead_letters_rather_than_importing_nothing(conn):
    from app import import_spool

    with pytest.raises(import_spool.SpoolMissing):
        _run_upload(conn, 999999, dry_run=False)


def test_csv_path_runs_are_unaffected_and_default_to_writing(tmp_path, conn):
    """No dry_run key in the payload means the existing /ingest form and the
    scheduler keep their fire-and-report behaviour."""
    ref = _write(tmp_path / "e.csv", [_lj("A1", "Composite")])
    res = _run(conn, ref)
    assert res["dry_run"] is False
    assert conn.execute(
        "SELECT count(*) c FROM item_mirror WHERE item_ref='A1'").fetchone()["c"] == 1


def test_dry_run_does_not_write_a_reclassification_it_still_reports(conn):
    """The third of the handler's three write points: an already-mirrored MD
    item that BC has since declassified to NI MP. A preview must observe and
    report the reclassification -- counted, and anomalied -- without touching
    the mirror. Every other new fixture in this file uses _lj()'s default
    razred="RAZRED IIA", so this is the only test that reaches this branch."""
    mirrored = _spool_items(conn, [_lj("A1", "Composite", razred="RAZRED IIA")])
    _run_upload(conn, mirrored, dry_run=False)
    assert _mirror(conn, "A1")["md_flag"] is True

    declassified = _spool_items(conn, [_lj("A1", "Composite", razred="NI MP")])
    res = _run_upload(conn, declassified, dry_run=True)

    # Unchanged: the preview observed the reclassification but wrote nothing.
    assert _mirror(conn, "A1")["md_flag"] is True
    assert res["reclassified_non_md"] == 1
    assert res["anomalies"] == []
    kinds = {(a["kind"], a["subject"]) for a in res["anomalies_preview"]}
    assert ("reclassified_non_md", "A1") in kinds


def test_dry_run_through_the_runner_writes_no_anomaly_ledger_rows(conn):
    """The report-shape tests above (anomalies == [] / anomalies_preview
    populated) are one inference away from the actual hazard this task exists
    to prevent: a row landing in data_anomaly. Drive a dry run through the
    real claim -> handler -> finish loop -- the only path that writes
    data_anomaly, since ingest.run no longer self-records -- and prove the
    table gains nothing. Compared as a before/after count, not asserted at
    zero, so this stays honest if a fixture ever seeds the table."""
    uid = _spool_items(conn, [_lj("A1", "Composite", dobav="")])   # missing mfr_ref
    before = conn.execute("SELECT count(*) c FROM data_anomaly").fetchone()["c"]

    result = _run_via_runner(
        conn, {"upload_id": uid}, source="upload", catalogue="LJ", dry_run=True)

    after = conn.execute("SELECT count(*) c FROM data_anomaly").fetchone()["c"]
    assert after == before
    assert result["anomalies"] == []
    assert {a["kind"] for a in result["anomalies_preview"]} >= {"mfr_ref_missing"}


def test_log_line_names_whether_the_run_was_a_dry_run(conn, caplog):
    """'did last night's import actually write?' must be answerable from the
    summary log line alone -- a preview and a real ingest must not log
    identically."""
    uid = _spool_items(conn, [_lj("A1", "Composite")])
    with caplog.at_level(logging.INFO, logger="dentalia.handler.ingest"):
        _run_upload(conn, uid, dry_run=True)
    assert "dry_run=True" in caplog.text

    caplog.clear()
    uid2 = _spool_items(conn, [_lj("A2", "Bur")])
    with caplog.at_level(logging.INFO, logger="dentalia.handler.ingest"):
        _run_upload(conn, uid2, dry_run=False)
    assert "dry_run=False" in caplog.text


# --------------------------------------------------------------------------- #
# Copied item cards (2026-12-08). Dentalia creates an item in BC by copying a
# similar one, and the copy carries our three fields, link included. The sync
# reads every item, so it is where a link that is not the item's own is seen.
# --------------------------------------------------------------------------- #
_BASE = "https://api.cw.dentalia.si"


def _link_cfg(base_url=_BASE, link_key="k"):
    base = load_config()
    return dataclasses.replace(
        base, web=dataclasses.replace(base.web, public_base_url=base_url, bc_link_key=link_key))


def _odata(no, url=""):
    return {"no": no, "description": f"ITEM {no}", "vendorItemNo": f"V-{no}",
            "manufacturerCode": "011", "pteMedicalDeviceClass": "RAZRED I",
            "pteWarehouseURL": url, "pteValidDeclarationOfConformity": bool(url),
            "pteValidCECertificate": False}


def _reset_jobs(conn):
    return conn.execute(
        "SELECT payload FROM job WHERE type='bc.push' ORDER BY id").fetchall()


def test_a_copied_card_is_counted_flagged_and_queued_for_a_reset(conn):
    records = [
        _odata("000 BCS1 000", f"{_BASE}/item/000%20BCS1%20000?k=k"),
        _odata("000 BCR1 000", f"{_BASE}/item/000%20BCS1%20000?k=k"),
        _odata("605275", ""),
    ]
    rep = _run_via_runner(conn, "odata", source="bc_odata", records=records,
                          cfg=_link_cfg())

    assert rep["foreign_url"] == 1
    jobs = _reset_jobs(conn)
    assert len(jobs) == 1
    assert jobs[0]["payload"]["item_refs"] == ["000 BCR1 000"]
    assert jobs[0]["payload"]["reset"] is True
    row = conn.execute(
        "SELECT detail FROM data_anomaly WHERE kind='bc_url_foreign'").fetchall()
    assert [r["detail"] for r in row] == [
        {"url": f"{_BASE}/item/000%20BCS1%20000?k=k", "doc": True, "ce": False}]


def test_a_dry_run_counts_a_copied_card_and_queues_nothing(conn):
    records = [_odata("000 BCR1 000", f"{_BASE}/item/000%20BCS1%20000?k=k")]
    rep = _run(conn, "odata", source="bc_odata", records=records, cfg=_link_cfg(),
               dry_run=True)

    assert rep["foreign_url"] == 1
    assert _reset_jobs(conn) == []


def test_no_copied_card_queues_no_push(conn):
    records = [_odata("000 BCS1 000", f"{_BASE}/item/000%20BCS1%20000?k=k"),
               _odata("605275", "")]
    rep = _run(conn, "odata", source="bc_odata", records=records, cfg=_link_cfg())

    assert rep["foreign_url"] == 0
    assert _reset_jobs(conn) == []


def test_without_our_link_settings_nothing_is_called_foreign(conn):
    """A worker without WEB_PUBLIC_BASE_URL would otherwise call every pushed
    item's link foreign and queue a reset for each."""
    records = [_odata("000 BCR1 000", f"{_BASE}/item/000%20BCS1%20000?k=k")]
    rep = _run(conn, "odata", source="bc_odata", records=records,
               cfg=_link_cfg(base_url=""))

    assert rep["foreign_url"] == 0
    assert _reset_jobs(conn) == []


def test_a_copied_card_from_a_non_device_item_is_caught_too(conn):
    record = dict(_odata("ND2", f"{_BASE}/item/ND1?k=k"), pteMedicalDeviceClass="NI MP")
    rep = _run(conn, "odata", source="bc_odata", records=[record], cfg=_link_cfg())

    assert rep["foreign_url"] == 1
    assert [j["payload"]["item_refs"] for j in _reset_jobs(conn)] == [["ND2"]]


def test_resets_go_in_batches_like_every_other_push(conn, monkeypatch):
    """A config slip (a changed link key) makes every pushed item foreign; one
    job of thousands of PATCHes would outlive the visibility timeout."""
    monkeypatch.setattr(ih, "BC_RESET_BATCH", 2)
    records = [_odata(f"C{i}", f"{_BASE}/item/ORIG?k=k") for i in range(5)]
    _run(conn, "odata", source="bc_odata", records=records, cfg=_link_cfg())

    assert [j["payload"]["item_refs"] for j in _reset_jobs(conn)] == [
        ["C0", "C1"], ["C2", "C3"], ["C4"]]


def test_an_item_read_twice_is_reset_once(conn):
    records = [_odata("C1", f"{_BASE}/item/ORIG?k=k")] * 2
    _run(conn, "odata", source="bc_odata", records=records, cfg=_link_cfg())

    assert [j["payload"]["item_refs"] for j in _reset_jobs(conn)] == [["C1"]]


# --------------------------------------------------------------------------- #
# Unknown manufacturer code (Denis, 2026-12-09). RESOLVE files an item whose
# code has no alias under the bare code. The sync says so, once per run, so a
# person adds the manufacturer and regroups before documents attach.
# --------------------------------------------------------------------------- #
def _alias(conn, code, source="vendor-master"):
    conn.execute(
        "INSERT INTO manufacturer_alias (raw_name, canonical_name, source) "
        "VALUES (%s, %s, %s)", (code, f"MFR {code}", source))


@pytest.fixture
def sent(monkeypatch):
    calls = []
    monkeypatch.setattr(ih.alerts, "notify",
                        lambda url, title, message, **kw: calls.append((title, message)) or True)
    return calls


def _alert_cfg():
    base = load_config()
    return dataclasses.replace(
        base, alerts=dataclasses.replace(base.alerts, webhook_url="https://ntfy.example/t"))


def test_an_unknown_manufacturer_code_is_counted_flagged_and_alerted_once(conn, sent):
    records = [dict(_odata("N1"), manufacturerCode="10999"),
               dict(_odata("N2"), manufacturerCode="10999"),
               _odata("K1")]
    _alias(conn, "011")
    rep = _run_via_runner(conn, "odata", source="bc_odata", records=records,
                          cfg=_alert_cfg())

    assert rep["mfr_code_unknown"] == 2
    kinds = conn.execute(
        "SELECT subject, detail FROM data_anomaly "
        " WHERE kind='manufacturer_code_unknown' ORDER BY subject").fetchall()
    assert [(k["subject"], k["detail"]) for k in kinds] == [
        ("N1", {"code": "10999"}), ("N2", {"code": "10999"})]
    assert len(sent) == 1
    assert "10999" in sent[0][1]
    # Not held: the item is mirrored and grouped as before; regroup repairs it.
    assert conn.execute(
        "SELECT count(*) AS n FROM job WHERE type='resolve.group'").fetchone()["n"] == 3


def test_a_code_resolve_seeded_by_itself_is_still_unknown(conn, sent):
    """RESOLVE writes `code -> code` on a miss; that row is not a manufacturer."""
    _alias(conn, "011", source="self-seed")
    rep = _run(conn, "odata", source="bc_odata", records=[_odata("K1")],
               cfg=_alert_cfg())

    assert rep["mfr_code_unknown"] == 1
    assert len(sent) == 1


def test_a_known_code_sends_nothing(conn, sent):
    _alias(conn, "011")
    rep = _run(conn, "odata", source="bc_odata", records=[_odata("K1")],
               cfg=_alert_cfg())

    assert rep["mfr_code_unknown"] == 0
    assert sent == []


def test_a_dry_run_counts_an_unknown_code_and_alerts_nobody(conn, sent):
    rep = _run(conn, "odata", source="bc_odata", records=[_odata("K1")],
               cfg=_alert_cfg(), dry_run=True)

    assert rep["mfr_code_unknown"] == 1
    assert sent == []


def test_an_unchanged_item_is_not_reported_again(conn, sent):
    _run(conn, "odata", source="bc_odata", records=[_odata("K1")], cfg=_alert_cfg())
    sent.clear()
    rep = _run(conn, "odata", source="bc_odata", records=[_odata("K1")],
               cfg=_alert_cfg())

    assert rep["mfr_code_unknown"] == 0
    assert sent == []


# --------------------------------------------------------------------------- #
# Manufacturers before items (ruling 2026-10-05). A BC read brings the
# manufacturer list in first, so a new manufacturer's first item is grouped
# under its name. Missing until 2026-12-28, when SDI (10207) arrived as a code.
# --------------------------------------------------------------------------- #
@pytest.fixture
def no_playbooks(monkeypatch):
    """The real playbooks claim codes this file's two-row master lacks."""
    monkeypatch.setattr("app.playbooks.load_playbooks", lambda *a, **k: ())


def _mfr(code, name):
    return {"code": code, "name": name, "systemId": "x"}


def _run_bc(conn, items, manufacturers, *, dry_run=False):
    payload = {"source": "bc_odata", "ref": "odata", "catalogue": "LJ"}
    if dry_run:
        payload["dry_run"] = True
    return ih.handle_ingest_run(
        conn, {"id": 1, "payload": payload, "priority": "delta"},
        cfg=_alert_cfg(), records=items, manufacturer_records=manufacturers)


def _alias_of(conn, code):
    row = conn.execute("SELECT canonical_name FROM manufacturer_alias WHERE raw_name=%s",
                       (code,)).fetchone()
    return row and row["canonical_name"]


def test_a_new_manufacturer_is_added_before_its_first_item(conn, sent, no_playbooks):
    rep = _run_bc(conn, [dict(_odata("8800535"), manufacturerCode="10207")],
                  [_mfr("10207", "SDI")])

    assert rep["manufacturers"]["added"] == [["10207", "SDI"]]
    assert _alias_of(conn, "10207") == "SDI"
    assert conn.execute(
        "SELECT m.canonical_name FROM manufacturer m "
        "JOIN manufacturer_bc_code c ON c.manufacturer_id = m.id "
        "WHERE c.code='10207'").fetchone()["canonical_name"] == "SDI"
    assert rep["mfr_code_unknown"] == 0
    assert sent == []

    from app.handlers.resolve import handle_resolve_group
    job = conn.execute("SELECT * FROM job WHERE type='resolve.group'").fetchone()
    handle_resolve_group(conn, job)
    assert conn.execute(
        "SELECT canonical_manufacturer FROM item_group").fetchone()[
            "canonical_manufacturer"] == "SDI"


def test_a_code_already_in_the_master_but_never_seeded_is_healed(conn, sent, no_playbooks):
    """`vendor-master --apply` by hand without the seed and alias steps after it
    (EKOM, 10204, waited nine days like that)."""
    conn.execute("INSERT INTO vendor_master (code_source, code, name, import_batch) "
                 "VALUES ('LJ', '10204', 'EKOM', 'by-hand')")
    rep = _run_bc(conn, [], [_mfr("10204", "EKOM")])

    assert rep["manufacturers"]["added"] == []
    assert _alias_of(conn, "10204") == "EKOM"


def test_a_renamed_manufacturer_stops_the_run_before_any_item(conn, sent, no_playbooks):
    _run_bc(conn, [], [_mfr("011", "OLD NAME")])
    with pytest.raises(Exception, match="011.*OLD NAME.*NEW NAME"):
        with conn.transaction():
            _run_bc(conn, [_odata("A1")], [_mfr("011", "NEW NAME"), _mfr("10207", "SDI")])

    assert _mirror(conn, "A1") is None
    assert _alias_of(conn, "011") == "OLD NAME"
    assert _alias_of(conn, "10207") is None


def test_a_seed_conflict_stops_the_run_and_names_it(conn, sent, no_playbooks):
    """SDI's name already belongs to another manufacturer: a person decides."""
    other = conn.execute("INSERT INTO manufacturer (canonical_name) VALUES ('OTHER') "
                         "RETURNING id").fetchone()["id"]
    conn.execute("INSERT INTO manufacturer_name (name_folded, name, manufacturer_id, kind) "
                 "VALUES ('sdi', 'SDI', %s, 'alias')", (other,))
    with pytest.raises(Exception, match="SDI"):
        with conn.transaction():
            _run_bc(conn, [_odata("A1")], [_mfr("10207", "SDI")])

    assert _mirror(conn, "A1") is None
    assert conn.execute("SELECT count(*) AS n FROM vendor_master").fetchone()["n"] == 0


def test_a_dry_run_reports_manufacturers_and_writes_none(conn, sent, no_playbooks):
    _run_bc(conn, [], [_mfr("011", "OLD NAME")])
    rep = _run_bc(conn, [dict(_odata("N1"), manufacturerCode="10207")],
                  [_mfr("011", "NEW NAME"), _mfr("10207", "SDI")], dry_run=True)

    assert rep["manufacturers"]["added"] == [["10207", "SDI"]]
    assert rep["manufacturers"]["renamed"] == [["011", "OLD NAME", "NEW NAME"]]
    assert _alias_of(conn, "10207") is None
    # The apply would add it first, so the preview does not call it unknown.
    assert rep["mfr_code_unknown"] == 0


def test_a_group_left_under_the_bare_code_is_reported_to_a_person(conn, sent, no_playbooks):
    _alias(conn, "10207", source="self-seed")
    conn.execute("UPDATE manufacturer_alias SET canonical_name='10207' WHERE raw_name='10207'")
    conn.execute("INSERT INTO item_group (canonical_manufacturer) VALUES ('10207')")
    rep = _run_bc(conn, [], [_mfr("10207", "SDI")])

    assert rep["manufacturers"]["orphaned_groups"] == 1
    assert len(sent) == 1 and "regroup" in sent[0][1]


def test_an_unchanged_master_writes_nothing_again(conn, sent, no_playbooks):
    _run_bc(conn, [], [_mfr("10207", "SDI")])
    rep = _run_bc(conn, [], [_mfr("10207", "SDI")])

    assert rep["manufacturers"] == {
        "seen": 1, "added": [], "renamed": [], "disappeared": [], "orphaned_groups": 0}


def test_the_worker_reads_the_manufacturer_page_before_the_item_page(
        conn, sent, no_playbooks, monkeypatch):
    urls = []

    class FakeBc:
        def __init__(self, *a, **k): pass

        def get(self, url):
            urls.append(url)
            if url.endswith("/allmanufacturers"):
                return {"value": [_mfr("10207", "SDI")]}
            return {"value": [dict(_odata("8800535"), manufacturerCode="10207")]}

        def close(self): pass

    monkeypatch.setattr("app.adapters.bc_client.BcClient", FakeBc)
    base = _alert_cfg()
    cfg = dataclasses.replace(base, bc=dataclasses.replace(base.bc, base_url="http://bc/x"))
    rep = _run(conn, "http://bc/x/allitems", source="bc_odata", cfg=cfg)

    assert urls == ["http://bc/x/allmanufacturers", "http://bc/x/allitems"]
    assert rep["mfr_code_unknown"] == 0 and rep["seen"] == 1
