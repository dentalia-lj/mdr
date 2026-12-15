"""Filed, but maybe ours (Today card, 2026-11-13): `web/filed_matches.py`.

A filed document has no item link: VALIDATE found no Business Central number
of its manufacturer in what it prints. This check looks again, more loosely,
and only suggests. Four kinds, strongest first: the same number once spaces,
dots and dashes are dropped; the same number once leading zeros are dropped;
one number is the other with something in front; and, since 2026-12-04, one
number is the other with one to three letters added at the end.
"""
from __future__ import annotations

import json
import uuid

import pytest

from web import filed_matches
from web.filed_matches import EXACT, PREFIX, SUFFIX, ZEROS


@pytest.mark.parametrize("printed, item_ref, mfr_ref, kind", [
    # the same number
    ("541440", "541440", None, EXACT),
    ("606.20.110", "60620110", None, EXACT),
    ("25881E", "25881 E", None, EXACT),
    ("lup0499000", "LUP0499000", None, EXACT),
    ("Ti250PLT-2", "X-1", "TI250PLT-2", EXACT),
    # leading zeros, on either side
    ("000529397", "529397", None, ZEROS),
    ("12792", "012792", None, ZEROS),
    ("017", "17", None, ZEROS),
    # a prefix, on either side
    ("0541", "6050541", None, PREFIX),
    ("1101-", "UP-1101", None, PREFIX),
    ("151SS", "02T151SS", None, PREFIX),
    ("60111101", "11101", None, PREFIX),
    ("25002", "X-2", "60625002", PREFIX),
    ("++J022MD0064KC003264", "003264", None, PREFIX),   # GC's barcode in front
    # GC's newer numbers are 10 and six digits of their own (2026-12-15): doc
    # 119 prints 10003205, Tooth Mousse, and 003205 is Fuji I. All 33 such
    # matches on the server were another product.
    ("10003205", "003205", None, None),
    ("010001407", "001407", None, None),
    ("10003205", "X-3", "003205", None),
    ("10003205", "10003205", None, EXACT),
    ("1000320", "00320", None, PREFIX),      # seven digits: not that shape
    # Four characters are little to go on (2026-12-15): they have to be one
    # piece of the BC number, with no letter attached. Shofu doc 451 prints
    # 4-digit stone codes that ended 21 unrelated numbers.
    ("0014", "314 6830 014", None, None),
    ("0203", "CE0203", None, None),
    ("0203", "X-4", "CE0203", None),
    ("0203", "CE-0203", None, PREFIX),
    ("30014", "314 6830 014", None, PREFIX),    # five characters may span pieces
    # one to three letters added at the end, on either side (Neodent doc 3651)
    ("135.113-ET", "135.113", None, SUFFIX),
    ("613813AN", "613813", None, SUFFIX),
    ("2030-151-01", "2030-151-01E", None, SUFFIX),
    ("003438", "X-1", "003438-O", SUFFIX),
    # not a suffix
    ("1234AN", "1234", None, None),          # fewer than 5 characters left
    ("613813ANSI", "613813", None, None),    # four letters
    ("61381312", "613813", None, None),      # digits added, not letters
    ("613813AN", "613813WW", None, None),    # two different suffixes
    ("ABCDEFG", "ABCDE", None, None),        # a word, not a number and a suffix
    # not a match
    ("541", "6050541", None, None),          # printed side too short for a prefix
    ("60111101", "1101", None, None),        # BC side too short for a prefix
    ("0000", "0", None, None),               # nothing left once zeros go
    ("", "541440", None, None),
    ("541440", "541441", None, None),
])
def test_classify(printed, item_ref, mfr_ref, kind):
    assert filed_matches.classify(printed, item_ref, mfr_ref) == kind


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


def _doc(conn, manufacturer, *, status="filed", doc_type="DoC"):
    return conn.execute(
        "INSERT INTO document (type, regulation, status, content_hash, archive_url, "
        "  coverage_scope, canonical_manufacturer) "
        "VALUES (%s,'MDR',%s,%s,'/a.pdf','group',%s) RETURNING doc_id",
        (doc_type, status, f"h-fm-{uuid.uuid4().hex[:12]}", manufacturer),
    ).fetchone()["doc_id"]


def _refs(conn, doc_id, refs, *, rev=1):
    conn.execute(
        "INSERT INTO evidence (doc_id, field, value, archive_url, page, verbatim, tier, "
        "  confidence, extracted_at, extract_rev) "
        "VALUES (%s,'ref_list',%s,'/a.pdf',1,'refs','T1',0.9,now(),%s)",
        (doc_id, json.dumps(refs), rev))


def test_a_filed_document_is_listed_under_its_strongest_kind(conn):
    _maker(conn, "ACMECO", "901")
    _item(conn, "6050541", "901", name="BASE PLATES PINK")
    _item(conn, "541440", "901", name="TRIPLEX")
    doc = _doc(conn, "ACMECO")
    _refs(conn, doc, ["0541", "541440"])

    found = filed_matches.find(conn)
    assert [(r.doc_id, r.kind) for r in found.rows] == [(doc, EXACT)]
    row = found.rows[0]
    assert (row.printed, row.item_ref, row.item_name, row.more) == ("541440", "541440", "TRIPLEX", 0)
    assert found.counts == {EXACT: 1, PREFIX: 0, SUFFIX: 0, ZEROS: 0}


def test_only_the_manufacturers_own_items_are_compared(conn):
    _maker(conn, "ACMECO", "901")
    _maker(conn, "OTHERCO", "902")
    _item(conn, "541440", "902")
    _refs(conn, _doc(conn, "ACMECO"), ["541440"])

    assert filed_matches.find(conn).rows == []


def test_a_document_with_an_item_or_another_status_is_left_out(conn):
    _maker(conn, "ACMECO", "901")
    _item(conn, "541440", "901")
    linked = _doc(conn, "ACMECO")
    _refs(conn, linked, ["541440"])
    conn.execute("INSERT INTO item_document (item_ref, doc_id, match_basis, status) "
                 "VALUES ('541440', %s, 'ref-item', 'staged')", (linked,))
    for status in ("staged", "production", "rejected"):
        _refs(conn, _doc(conn, "ACMECO", status=status), ["541440"])
    _refs(conn, _doc(conn, None), ["541440"])

    assert filed_matches.find(conn).rows == []


def test_only_the_latest_reading_of_the_numbers_counts(conn):
    _maker(conn, "ACMECO", "901")
    _item(conn, "541440", "901")
    doc = _doc(conn, "ACMECO")
    _refs(conn, doc, ["541440"], rev=1)
    _refs(conn, doc, ["999999"], rev=2)

    assert filed_matches.find(conn).rows == []


def test_more_counts_the_other_items_of_the_same_kind(conn):
    _maker(conn, "ACMECO", "901")
    # Two prefix matches and one that is no match at all: "+1 more".
    for ref in ("XX-9331", "UP-9331", "UP-9331-R"):
        _item(conn, ref, "901")
    _refs(conn, _doc(conn, "ACMECO"), ["9331"])

    [row] = filed_matches.find(conn).rows
    assert (row.kind, row.item_ref, row.more) == (PREFIX, "UP-9331", 1)


def test_more_leaves_out_items_of_a_weaker_kind(conn):
    _maker(conn, "ACMECO", "901")
    _item(conn, "742011", "901")
    _item(conn, "UP-742011", "901")
    _refs(conn, _doc(conn, "ACMECO"), ["742011"])

    [row] = filed_matches.find(conn).rows
    assert (row.kind, row.item_ref, row.more) == (EXACT, "742011", 0)


def test_rows_are_ordered_by_kind_then_manufacturer(conn):
    _maker(conn, "BCO", "901")
    _maker(conn, "ACO", "902")
    _item(conn, "6050541", "901")
    _item(conn, "529397", "902")
    _item(conn, "742011", "901")
    _item(conn, "742012", "902")
    prefix = _doc(conn, "BCO")
    _refs(conn, prefix, ["0541"])
    zeros = _doc(conn, "ACO")
    _refs(conn, zeros, ["000529397"])
    suffix = _doc(conn, "ACO")
    _refs(conn, suffix, ["742012AN"])
    exact_b = _doc(conn, "BCO")
    _refs(conn, exact_b, ["742011"])
    exact_a = _doc(conn, "ACO")
    _refs(conn, exact_a, ["742012"])

    found = filed_matches.find(conn)
    assert [r.doc_id for r in found.rows] == [exact_a, exact_b, prefix, suffix, zeros]
    assert found.counts == {EXACT: 2, PREFIX: 1, SUFFIX: 1, ZEROS: 1}
    assert found.total == 5


def test_a_reading_that_is_not_a_list_is_skipped(conn):
    _maker(conn, "ACMECO", "901")
    _item(conn, "541440", "901")
    doc = _doc(conn, "ACMECO")
    conn.execute(
        "INSERT INTO evidence (doc_id, field, value, archive_url, page, verbatim, tier, "
        "  confidence, extracted_at) "
        "VALUES (%s,'ref_list','not json','/a.pdf',1,'refs','T1',0.9,now())", (doc,))

    assert filed_matches.find(conn).rows == []


def test_the_index_agrees_with_classify():
    # Every pair from a set of numbers built to hit each kind and each length
    # boundary: the lookup and the plain comparison must give the same answer.
    numbers = ["541440", "0541440", "6050541", "0541", "541", "UP-1101", "1101-",
               "02T151SS", "151SS", "11101", "60111101", "1101", "000529397",
               "529397", "017", "17", "0", "0000", "606.20.110", "60620110",
               "S-tip", "STIP", "A12345", "12345",
               "135.113-ET", "135.113", "135113E", "135113ETXX", "12345AN", "1101AN",
               "0012345AN", "ABCDEFG", "ABCDE",
               "10003205", "003205", "010003205", "1003205", "3205", "03205",
               "314 6830 014", "0014", "30014", "CE0203", "CE-0203", "0203", "203"]
    items = [{"item_ref": n, "mfr_ref": None, "name": None,
              "k_item": filed_matches._key(n), "k_mfr": ""}
             for n in numbers]
    keys = {filed_matches._key(n) for n in numbers}
    for idx in (filed_matches._Index(items), filed_matches._Index(items, keys)):
        for p in numbers:
            got = dict(idx.match(filed_matches._key(p)))
            want = {n: k for n in numbers if (k := filed_matches.classify(p, n))}
            assert got == want, p


@pytest.mark.parametrize("raw", ["606.20.110", "25881 E", "lup-0499/000", "ČŠŽ-12", "", "a_b"])
def test_the_sql_key_is_key(conn, raw):
    row = conn.execute("SELECT upper(regexp_replace(%s, '[^0-9A-Za-z]', '', 'g')) AS k",
                       (raw,)).fetchone()
    assert row["k"] == filed_matches._key(raw)


@pytest.mark.parametrize("printed, item_ref, mfr_ref, want", [
    # (kind, printed head, printed match, BC head, BC match, matched on the maker's number)
    ("606.20.110", "60620110", None, (EXACT, "", "606.20.110", "", "60620110", False)),
    ("K774CHE", "774CHE", None, (PREFIX, "K", "774CHE", "", "774CHE", False)),
    ("0541", "6050541", None, (PREFIX, "", "0541", "605", "0541", False)),
    ("000529397", "529397", None, (ZEROS, "000", "529397", "", "529397", False)),
    ("12792", "012792", None, (ZEROS, "", "12792", "0", "12792", False)),
    ("1101-", "UP-1101", "1101", (EXACT, "", "1101-", "", "1101", True)),
    ("9331", "UP-9331", None, (PREFIX, "", "9331", "UP-", "9331", False)),
])
def test_explain_shows_which_part_matched(printed, item_ref, mfr_ref, want):
    m = filed_matches.explain(printed, item_ref, mfr_ref, "NAME")
    assert (m.kind, m.printed_head, m.printed_match, m.bc_head, m.bc_match, m.via_maker) == want
    assert m.item_ref == item_ref and m.item_name == "NAME"
    assert (m.printed_tail, m.bc_tail) == ("", "")


@pytest.mark.parametrize("printed, item_ref, mfr_ref, want", [
    # (printed match, printed tail, BC match, BC tail, matched on the maker's number)
    ("135.113-ET", "135.113", None, ("135.113", "-ET", "135.113", "", False)),
    ("2030-151-01", "2030-151-01E", None, ("2030-151-01", "", "2030-151-01", "E", False)),
    ("613813AN", "X-1", "613 813", ("613813", "AN", "613 813", "", True)),
])
def test_explain_shows_the_suffix_apart_from_what_matched(printed, item_ref, mfr_ref, want):
    m = filed_matches.explain(printed, item_ref, mfr_ref, "NAME")
    assert m.kind == SUFFIX and (m.printed_head, m.bc_head) == ("", "")
    assert (m.printed_match, m.printed_tail, m.bc_match, m.bc_tail, m.via_maker) == want


def _publish(conn, item_ref, *, doc_type="DoC"):
    doc = _doc(conn, None, status="production", doc_type=doc_type)
    conn.execute("INSERT INTO item_document (item_ref, doc_id, match_basis, status) "
                 "VALUES (%s, %s, 'ref-item', 'production')", (item_ref, doc))


def test_an_item_that_already_has_a_current_document_of_the_type_is_marked(conn):
    # Neodent doc 3651: 135.113-ET is close to 135.113, which another
    # declaration already covers, so it may be a different product.
    _maker(conn, "ACMECO", "901")
    for ref in ("135.113", "135.114", "135.115"):
        _item(conn, ref, "901")
    _publish(conn, "135.113")
    _publish(conn, "135.114", doc_type="IFU")       # another type: not covered
    doc = _doc(conn, "ACMECO")
    _refs(conn, doc, ["135.113-ET", "135.114-ET", "135.115-ET"])

    [row] = filed_matches.find(conn).rows
    assert [(m.item_ref, m.covered) for m in row.matches] == [
        ("135.113", True), ("135.114", False), ("135.115", False)]
    assert row.covered == 1
    assert filed_matches.for_document(conn, doc).covered == 1


def test_for_document_gives_one_documents_row(conn):
    _maker(conn, "ACMECO", "901")
    for ref in ("UP-9331", "UP-9332"):
        _item(conn, ref, "901")
    doc = _doc(conn, "ACMECO")
    _refs(conn, doc, ["9331", "9332"])
    other = _doc(conn, "ACMECO")
    _refs(conn, other, ["nothing"])

    row = filed_matches.for_document(conn, doc)
    assert [(m.item_ref, m.printed, m.bc_head, m.bc_match) for m in row.matches] == [
        ("UP-9331", "9331", "UP-", "9331"), ("UP-9332", "9332", "UP-", "9332")]
    assert filed_matches.for_document(conn, other) is None
    published = _doc(conn, "ACMECO", status="production")
    _refs(conn, published, ["9331"])
    assert filed_matches.for_document(conn, published) is None


def test_a_document_without_an_issue_date_is_marked(conn):
    _maker(conn, "ACMECO", "901")
    _item(conn, "541440", "901")
    dated = _doc(conn, "ACMECO")
    conn.execute("UPDATE document SET validity_from='2024-01-01' WHERE doc_id=%s", (dated,))
    undated = _doc(conn, "ACMECO")
    for d in (dated, undated):
        _refs(conn, d, ["541440"])

    by_id = {r.doc_id: r for r in filed_matches.find(conn).rows}
    assert (by_id[dated].undated, by_id[undated].undated) == (False, True)


def test_a_whole_range_document_is_left_out(conn):
    # Items are added only to a document that covers specific items: the
    # picker is not offered on a whole-range one.
    _maker(conn, "ACMECO", "901")
    _item(conn, "541440", "901")
    doc = _doc(conn, "ACMECO")
    conn.execute("UPDATE document SET coverage_scope='manufacturer' WHERE doc_id=%s", (doc,))
    _refs(conn, doc, ["541440"])

    assert filed_matches.find(conn).rows == []
