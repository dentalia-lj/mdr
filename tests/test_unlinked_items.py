"""Missing items and Newer on file (Today's Printed, not linked list, 2026-12-14):
`web/unlinked_items.py`.

A published document covering specific items prints numbers that match items
of its manufacturer, but some of those items are not linked to it. Missing
items lists them; the exact and leading-zero ones whose document would become
the item's current one move to Newer on file. Spec:
docs/superpowers/specs/2026-12-14-link-recheck-design.md § 5.1.
"""
from __future__ import annotations

import json
import uuid
from datetime import date as D

import pytest

from web import unlinked_items
from web.filed_matches import EXACT, PREFIX, SUFFIX, ZEROS
from web.unlinked_items import Current


@pytest.mark.parametrize("doc, current, want", [
    (("MDR", D(2024, 1, 1)), ("MDD", D(2025, 1, 1)), True),    # MDR first, whatever the dates
    (("MDD", D(2025, 1, 1)), ("MDR", D(2020, 1, 1)), False),
    (("MDR", D(2025, 1, 1)), ("MDR", D(2024, 1, 1)), True),
    (("MDR", D(2024, 1, 1)), ("MDR", D(2024, 1, 1)), False),   # same date: both current already
    (("n.a.", D(2025, 1, 1)), ("MDD", D(2024, 1, 1)), True),   # n.a. competes with MDD by date
    (("n.a.", D(2025, 1, 1)), ("MDR", D(2020, 1, 1)), False),
    (("MDR", None), ("MDD", D(2020, 1, 1)), False),            # undated never counts as newer
    (("MDR", D(2025, 1, 1)), ("MDD", None), False),            # nor against an undated current
    (("MDD", D(2027, 1, 1)), ("MDD", D(2020, 1, 1)), False),   # after today: undated
    ((None, D(2025, 1, 1)), ("MDD", D(2024, 1, 1)), True),
])
def test_outranks(doc, current, want):
    assert unlinked_items.outranks(doc, current, today=D(2026, 12, 14)) is want


# --------------------------------------------------------------------------- #
# Seeding. Every helper takes `conn` (docs/test-infra.md § 3).
# --------------------------------------------------------------------------- #

def _maker(conn, canonical, code):
    conn.execute("INSERT INTO manufacturer (canonical_name) VALUES (%s) "
                 "ON CONFLICT DO NOTHING", (canonical,))
    conn.execute("INSERT INTO manufacturer_alias (raw_name, canonical_name, source) "
                 "VALUES (%s,%s,'vendor-master') ON CONFLICT DO NOTHING", (code, canonical))


def _item(conn, ref, code, *, name=None, mfr_ref=None):
    conn.execute(
        "INSERT INTO item_mirror (item_ref, name, manufacturer_raw, mfr_ref, md_flag, "
        "catalogue, updated_at) VALUES (%s,%s,%s,%s,true,'LJ',now())",
        (ref, name or f"widget {ref}", code, mfr_ref))


def _doc(conn, manufacturer, *, status="production", doc_type="DoC", regulation="MDR",
         issued: str | None = "2024-01-01", scope="group"):
    return conn.execute(
        "INSERT INTO document (type, regulation, status, content_hash, archive_url, "
        "  coverage_scope, canonical_manufacturer, validity_from) "
        "VALUES (%s,%s,%s,%s,'/a.pdf',%s,%s,%s) RETURNING doc_id",
        (doc_type, regulation, status, f"h-ui-{uuid.uuid4().hex[:12]}", scope,
         manufacturer, issued),
    ).fetchone()["doc_id"]


def _refs(conn, doc_id, refs, *, rev=1, raw=None):
    conn.execute(
        "INSERT INTO evidence (doc_id, field, value, archive_url, page, verbatim, tier, "
        "  confidence, extracted_at, extract_rev) "
        "VALUES (%s,'ref_list',%s,'/a.pdf',1,'refs','T1',0.9,now(),%s)",
        (doc_id, raw if raw is not None else json.dumps(refs), rev))


def _link(conn, item_ref, doc_id, *, status="production", basis="ref-item"):
    conn.execute("INSERT INTO item_document (item_ref, doc_id, match_basis, status) "
                 "VALUES (%s,%s,%s,%s)", (item_ref, doc_id, basis, status))


def _missing(found):
    return [(m.doc_id, [x.item_ref for x in m.matches]) for m in found.missing]


# --------------------------------------------------------------------------- #
# Missing items
# --------------------------------------------------------------------------- #

def test_a_published_document_lists_an_item_it_prints_and_does_not_link(conn):
    _maker(conn, "ACMECO", "901")
    _item(conn, "541440", "901")
    _item(conn, "541441", "901")
    doc = _doc(conn, "ACMECO")
    _refs(conn, doc, ["541440", "541441"])
    _link(conn, "541441", doc)

    found = unlinked_items.find(conn)

    assert _missing(found) == [(doc, ["541440"])]
    assert found.missing[0].matches[0].kind == EXACT
    assert found.missing[0].counts == {EXACT: 1}
    assert found.newer == []


@pytest.mark.parametrize("status", ["production", "staged", "rejected", "retracted"])
def test_a_link_in_any_status_keeps_the_item_off(conn, status):
    _maker(conn, "ACMECO", "901")
    _item(conn, "541440", "901")
    doc = _doc(conn, "ACMECO")
    _refs(conn, doc, ["541440"])
    _link(conn, "541440", doc, status=status)

    found = unlinked_items.find(conn)

    assert found.missing == []
    assert found.newer == []


@pytest.mark.parametrize("kw", [
    {"status": "filed"}, {"status": "superseded"}, {"status": "staged"},
    {"status": "rejected"}, {"scope": "manufacturer"}, {"manufacturer": None},
])
def test_only_published_group_documents_with_a_manufacturer_are_scanned(conn, kw):
    _maker(conn, "ACMECO", "901")
    _item(conn, "541440", "901")
    kw = dict(kw)
    doc = _doc(conn, kw.pop("manufacturer", "ACMECO"), **kw)
    _refs(conn, doc, ["541440"])

    assert unlinked_items.find(conn).missing == []


def test_a_listing_brands_items_count(conn, monkeypatch):
    """Komet lists WOODCO as a subcontractor: a WOODCO document printing a
    Komet number lists that item, as Link checks accepts the link."""
    from app import subcontractors
    from app.playbooks import Playbook
    monkeypatch.setattr(subcontractors, "_loaded", lambda playbooks: (
        Playbook(slug="kometco", manufacturer="KOMETCO", subcontractors=("WOODCO",)),))
    _maker(conn, "KOMETCO", "977")
    _maker(conn, "WOODCO", "930")
    _item(conn, "541440", "977")
    doc = _doc(conn, "WOODCO")
    _refs(conn, doc, ["541440"])

    assert _missing(unlinked_items.find(conn)) == [(doc, ["541440"])]


def test_another_manufacturers_item_is_not_compared(conn):
    _maker(conn, "ACMECO", "901")
    _maker(conn, "OTHERCO", "902")
    _item(conn, "541440", "902")
    doc = _doc(conn, "ACMECO")
    _refs(conn, doc, ["541440"])

    assert unlinked_items.find(conn).missing == []


def test_only_the_latest_reading_counts(conn):
    _maker(conn, "ACMECO", "901")
    _item(conn, "541440", "901")
    _item(conn, "541441", "901")
    doc = _doc(conn, "ACMECO")
    _refs(conn, doc, ["541440"], rev=1)
    _refs(conn, doc, ["541441"], rev=2)

    assert _missing(unlinked_items.find(conn)) == [(doc, ["541441"])]


@pytest.mark.parametrize("raw", ['"541440"', '{"a": 1}'])
def test_a_reading_that_is_not_a_list_is_skipped(conn, raw):
    _maker(conn, "ACMECO", "901")
    _item(conn, "541440", "901")
    doc = _doc(conn, "ACMECO")
    _refs(conn, doc, None, raw=raw)

    found = unlinked_items.find(conn)

    assert found.missing == []
    assert found.newer == []


def test_an_item_matched_twice_is_listed_once_under_its_strongest_kind(conn):
    _maker(conn, "ACMECO", "901")
    _item(conn, "541440", "901")
    doc = _doc(conn, "ACMECO")
    _refs(conn, doc, ["0541440", "541440"])

    found = unlinked_items.find(conn)

    assert _missing(found) == [(doc, ["541440"])]
    assert found.missing[0].matches[0].kind == EXACT
    assert found.missing[0].matches[0].printed == "541440"


def test_covered_counts_items_with_a_current_document_of_the_type(conn):
    _maker(conn, "ACMECO", "901")
    _item(conn, "541440", "901")
    _item(conn, "541441", "901")
    later = _doc(conn, "ACMECO", issued="2025-01-01")     # a current DoC, dated later
    _link(conn, "541440", later)
    ifu = _doc(conn, "ACMECO", doc_type="IFU")             # current, but another type
    _link(conn, "541441", ifu)
    doc = _doc(conn, "ACMECO")
    _refs(conn, doc, ["541440", "541441"])

    found = unlinked_items.find(conn)

    assert _missing(found) == [(doc, ["541440", "541441"])]
    assert found.missing[0].covered == 1
    assert {m.item_ref: m.covered for m in found.missing[0].matches} == {
        "541440": True, "541441": False}
    assert found.newer == []


# --------------------------------------------------------------------------- #
# Newer on file
# --------------------------------------------------------------------------- #

def test_a_newer_dated_document_moves_to_newer_on_file(conn):
    _maker(conn, "ACMECO", "901")
    _item(conn, "541440", "901")
    old = _doc(conn, "ACMECO", regulation="MDD", issued="2020-01-01")
    _link(conn, "541440", old)
    doc = _doc(conn, "ACMECO", regulation="MDR", issued="2024-01-01")
    _refs(conn, doc, ["541440"])

    found = unlinked_items.find(conn)

    assert found.missing == []
    assert [(n.doc_id, n.match.item_ref) for n in found.newer] == [(doc, "541440")]
    n = found.newer[0]
    assert (n.doc_type, n.manufacturer, n.regulation, n.issued) == (
        "DoC", "ACMECO", "MDR", D(2024, 1, 1))
    assert n.current == [Current(old, "MDD", D(2020, 1, 1))]


def test_a_leading_zeros_match_moves_to_newer_on_file(conn):
    _maker(conn, "ACMECO", "901")
    _item(conn, "541440", "901")
    old = _doc(conn, "ACMECO", regulation="MDD", issued="2020-01-01")
    _link(conn, "541440", old)
    doc = _doc(conn, "ACMECO")
    _refs(conn, doc, ["000541440"])

    found = unlinked_items.find(conn)

    assert found.missing == []
    assert [(n.doc_id, n.match.kind) for n in found.newer] == [(doc, ZEROS)]


def test_newer_must_beat_every_current_document(conn):
    """Docs 1897 and 1911 on the server: two MDR DoCs of the same date, both
    current for the same items (2026-12-14)."""
    _maker(conn, "ACMECO", "901")
    _item(conn, "541440", "901")
    a = _doc(conn, "ACMECO", issued="2022-03-18")
    b = _doc(conn, "ACMECO", issued="2022-03-18")
    _link(conn, "541440", a)
    _link(conn, "541440", b)
    newer = _doc(conn, "ACMECO", issued="2023-01-01")
    _refs(conn, newer, ["541440"])
    same = _doc(conn, "ACMECO", issued="2022-03-18")
    _refs(conn, same, ["541440"])

    found = unlinked_items.find(conn)

    assert [(n.doc_id, [c.doc_id for c in n.current]) for n in found.newer] == [
        (newer, [a, b])]
    assert _missing(found) == [(same, ["541440"])]


def test_a_prefix_or_suffix_match_never_moves_to_newer(conn):
    _maker(conn, "ACMECO", "901")
    _item(conn, "135.113", "901")
    old = _doc(conn, "ACMECO", regulation="MDD", issued="2020-01-01")
    _link(conn, "135.113", old)
    doc = _doc(conn, "ACMECO", issued="2024-01-01")
    _refs(conn, doc, ["135.113-ET"])

    found = unlinked_items.find(conn)

    assert found.newer == []
    assert _missing(found) == [(doc, ["135.113"])]
    assert found.missing[0].matches[0].kind == SUFFIX


def test_an_undated_document_stays_in_missing(conn):
    _maker(conn, "ACMECO", "901")
    _item(conn, "541440", "901")
    old = _doc(conn, "ACMECO", regulation="MDD", issued="2020-01-01")
    _link(conn, "541440", old)
    doc = _doc(conn, "ACMECO", issued=None)
    _refs(conn, doc, ["541440"])

    found = unlinked_items.find(conn)

    assert found.newer == []
    assert _missing(found) == [(doc, ["541440"])]


def test_found_counts(conn):
    _maker(conn, "ACMECO", "901")
    for ref in ("541440", "541441", "541442", "541443", "541444"):
        _item(conn, ref, "901")
    first = _doc(conn, "ACMECO")
    _refs(conn, first, ["541440", "541441", "541442"])
    old = _doc(conn, "ACMECO", regulation="MDD", issued="2020-01-01")
    _link(conn, "541444", old)
    second = _doc(conn, "ACMECO")
    _refs(conn, second, ["541443", "541444"])

    found = unlinked_items.find(conn)

    assert found.missing_items == 4
    assert len(found.newer) == 1
    assert found.problems == 5


def test_found_counts_kinds_over_every_document_in_the_cards_order(conn):
    """The key above the list: same number, prefix, suffix, leading zeros
    (`filed_matches.WORDS`), kinds with no match left out."""
    _maker(conn, "ACMECO", "901")
    for ref in ("541440", "541441", "6050541"):
        _item(conn, ref, "901")
    first = _doc(conn, "ACMECO")
    _refs(conn, first, ["0541441", "541440"])
    second = _doc(conn, "ACMECO")
    _refs(conn, second, ["0541"])

    counts = unlinked_items.find(conn).counts

    assert list(counts.items()) == [(EXACT, 1), (PREFIX, 1), (ZEROS, 1)]


# --------------------------------------------------------------------------- #
# One document, for its item picker (Denis 2026-12-14: the picker lists these
# first on a published document, as it does on a filed one)
# --------------------------------------------------------------------------- #

def test_for_document_lists_every_unlinked_match_of_one_document(conn):
    """Both sections' items, strongest kind first: the picker offers all of
    them, a newer document's item as much as any other."""
    _maker(conn, "ACMECO", "901")
    for ref in ("541440", "541441", "6050541"):
        _item(conn, ref, "901")
    old = _doc(conn, "ACMECO", regulation="MDD", issued="2020-01-01")
    _link(conn, "541441", old)
    doc = _doc(conn, "ACMECO")
    _refs(conn, doc, ["541440", "541441", "0541"])
    other = _doc(conn, "ACMECO")
    _refs(conn, other, ["541440"])

    row = unlinked_items.for_document(conn, doc)

    assert (row.doc_id, row.manufacturer) == (doc, "ACMECO")
    assert [(m.item_ref, m.kind) for m in row.matches] == [
        ("541440", EXACT), ("541441", EXACT), ("6050541", PREFIX)]


def test_for_document_is_none_when_nothing_is_unlinked(conn):
    _maker(conn, "ACMECO", "901")
    _item(conn, "541440", "901")
    doc = _doc(conn, "ACMECO")
    _refs(conn, doc, ["541440"])
    _link(conn, "541440", doc)
    filed = _doc(conn, "ACMECO", status="filed")
    _refs(conn, filed, ["541440"])

    assert unlinked_items.for_document(conn, doc) is None
    assert unlinked_items.for_document(conn, filed) is None
