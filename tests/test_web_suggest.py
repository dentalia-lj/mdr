"""Suggest items on the Review panel: the button, the polling line and the
answer box (docs/decisions.md, 2026-12-09).

The web process is a producer only: the button enqueues one `suggest.items`
job and the box reads `item_suggestion` and `job`. Rows and jobs are seeded
directly; no test here runs the worker or a model.
"""

from __future__ import annotations

import ast
import html
import json
import pathlib
import re
from unittest.mock import ANY

import pytest
from fastapi.testclient import TestClient

from app.config import Web
from tests.conftest import TEST_API_URL
from web.app import REJECT_NOTE_MAX, create_app

ROOT = pathlib.Path(__file__).resolve().parents[1]
M = "SANOLABOR"


@pytest.fixture
def client(test_db_url, tmp_path):
    return TestClient(create_app(Web(api_database_url=TEST_API_URL, imports_dir=str(tmp_path))))


def _text(markup: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", markup))).strip()


def _mfr(conn, name=M):
    conn.execute("INSERT INTO manufacturer (canonical_name) VALUES (%s) ON CONFLICT DO NOTHING", (name,))
    conn.execute("INSERT INTO manufacturer_alias (raw_name, canonical_name, source) "
                 "VALUES (%s,%s,'vendor-master') ON CONFLICT (raw_name) DO NOTHING", (name, name))


def _item(conn, ref, name, raw=M):
    conn.execute("INSERT INTO item_mirror (item_ref, name, manufacturer_raw, md_flag, catalogue, "
                 "mirror_rev, updated_at) VALUES (%s,%s,%s,NULL,'LJ',1,now())", (ref, name, raw))


def _doc(conn, key, *, status="staged", scope="group", canonical=None, issued="2026-04-01"):
    return conn.execute(
        "INSERT INTO document (type, regulation, coverage_scope, content_hash, archive_url, status, "
        "validity_from, canonical_manufacturer) VALUES ('EC','MDR',%s,%s,%s,%s,%s,%s) "
        "RETURNING doc_id",
        (scope, f"sug-{key}", f"file:///archive/{key}__chirana.pdf", status, issued, canonical),
    ).fetchone()["doc_id"]


def _pick(ref, *, mfr=M, basis="printed-number", quote=None, checked=True):
    return {"item_ref": ref, "manufacturer": mfr, "basis": basis,
            "quote": quote if quote is not None else f"REF {ref}", "checked": checked}


def _row(conn, doc_id, *, outcome="found", items=(), covers="Sterile hypodermic needles.",
         job_id=None, asked_by="Nataša", asked_at=None):
    return conn.execute(
        "INSERT INTO item_suggestion (doc_id, job_id, asked_by, asked_at, model_id, outcome, "
        "covers, items, shortlist_size, dropped) "
        "VALUES (%s,%s,%s,COALESCE(%s::timestamptz, now()),'claude-haiku-5-5',%s,%s,%s,12,'{}') "
        "RETURNING id",
        (doc_id, job_id, asked_by, asked_at, outcome, covers, json.dumps(list(items))),
    ).fetchone()["id"]


def _job(conn, doc_id, status, *, created_at=None):
    return conn.execute(
        "INSERT INTO job (type, payload, dedupe_key, status, priority, created_at) "
        "VALUES ('suggest.items', %s, %s, %s::job_status, 'interactive', "
        "COALESCE(%s::timestamptz, now())) RETURNING id",
        (json.dumps({"doc_id": doc_id, "asked_by": "Nataša"}), f"suggest:{doc_id}", status,
         created_at),
    ).fetchone()["id"]


def _jobs(conn, type_="suggest.items"):
    return [r["payload"] for r in conn.execute(
        "SELECT payload FROM job WHERE type=%s ORDER BY id", (type_,)).fetchall()]


def _box(markup: str) -> str:
    """The suggest box inside a rendered panel: from its root to the `</div>`
    that closes it."""
    start = markup.index('<div class="suggest-box')
    depth = 0
    for tag in re.finditer(r"<(/?)div\b", markup[start:]):
        depth += -1 if tag.group(1) else 1
        if depth == 0:
            return markup[start:start + tag.end()]
    raise AssertionError("the suggest box is not closed")


def _panel(client, doc_id) -> str:
    r = client.get(f"/staging/{doc_id}/detail")
    assert r.status_code == 200
    return r.text


def _finish(conn, doc_id):
    conn.execute("UPDATE job SET status='done' WHERE dedupe_key=%s AND status IN "
                 "('pending','running','failed')", (f"suggest:{doc_id}",))


# --------------------------------------------------------------------------- #
# The button
# --------------------------------------------------------------------------- #

def test_the_button_is_offered_only_without_a_manufacturer(client, conn):
    _mfr(conn)
    open_ = _doc(conn, "open")
    named = _doc(conn, "named", canonical=M)
    published = _doc(conn, "pub", status="production")
    conn.commit()

    box = _box(_panel(client, open_))
    assert f'hx-post="/staging/{open_}/suggest"' in box
    button = re.search(r'<button[^>]*hx-post="/staging/\d+/suggest"[^>]*>([^<]*)</button>', box)
    assert button.group(1).strip() == "Find manufacturer and items"
    assert ("Not sure whose document this is? We read it and look for our items in it. "
            "Nothing is linked.") in _text(box)

    assert "suggest-box" not in _panel(client, named)
    for doc_id in (named, published):
        r = client.post(f"/staging/{doc_id}/suggest")
        assert r.status_code == 422
        assert ("This is only for a document on Review that has no manufacturer yet. "
                "Nothing was read.") in _text(r.text)
    assert client.post("/staging/999999/suggest").status_code == 422
    assert _jobs(conn) == []


def test_the_box_sits_under_why_and_outside_every_form(client, conn):
    doc_id = _doc(conn, "place")
    conn.commit()
    panel = _panel(client, doc_id)
    why = panel.index('<p class="why">')
    box = panel.index('<div class="suggest-box"')
    assert why < box < panel.index('class="retype-line"')
    before = panel[:box]
    assert before.count("<form") == before.count("</form>")


def test_pressing_it_enqueues_one_job_and_shows_reading(client, conn):
    doc_id = _doc(conn, "press")
    conn.commit()
    first = client.post(f"/staging/{doc_id}/suggest")
    second = client.post(f"/staging/{doc_id}/suggest")
    assert first.status_code == 200 and second.status_code == 200
    assert _jobs(conn) == [{"doc_id": doc_id, "asked_by": ANY}]          # deduped
    job = conn.execute("SELECT dedupe_key, priority::text AS p FROM job "
                       "WHERE type='suggest.items'").fetchone()
    assert job == {"dedupe_key": f"suggest:{doc_id}", "p": "interactive"}
    for r in (first, second, client.get(f"/staging/{doc_id}/suggest")):
        assert ("Reading the document. This usually takes under a minute. "
                "You can open other documents meanwhile.") in _text(r.text)


def test_asked_by_is_the_signed_in_user_or_the_placeholder(client, conn):
    doc_id = _doc(conn, "who")
    conn.commit()
    client.post(f"/staging/{doc_id}/suggest")
    assert _jobs(conn) == [{"doc_id": doc_id, "asked_by": "user:admin"}]


def test_pressing_it_changes_no_document_link_or_evidence(client, conn):
    _mfr(conn)
    _item(conn, "CH20112", "IGLA INJ. 0,9X40 CHIRANA 100KOS")
    doc_id = _doc(conn, "nochange")
    conn.execute("INSERT INTO item_document (item_ref, doc_id, match_basis, status) "
                 "VALUES ('CH20112', %s, 'name-family', 'staged')", (doc_id,))
    conn.commit()

    def snapshot():
        return (
            conn.execute("SELECT * FROM document WHERE doc_id=%s", (doc_id,)).fetchone(),
            conn.execute("SELECT * FROM item_document WHERE doc_id=%s ORDER BY item_ref",
                         (doc_id,)).fetchall(),
            conn.execute("SELECT * FROM evidence WHERE doc_id=%s ORDER BY id", (doc_id,)).fetchall(),
            conn.execute("SELECT count(*) AS n FROM item_suggestion").fetchone()["n"],
        )

    before = snapshot()
    client.post(f"/staging/{doc_id}/suggest")
    conn.rollback()
    assert snapshot() == before
    assert [r["type"] for r in conn.execute("SELECT type::text FROM job").fetchall()] \
        == ["suggest.items"]


def test_suggest_posts_with_an_invalid_corrected_date_in_the_panel(client, conn):
    """base.html's date guard stops a request only from a form inside
    `.review-side` (`elt.closest("form")`). The button is a bare hx-post
    outside every form, so a bad date in "Correct a fact first" cannot hold it
    up; and the route reads no form field, so whatever the browser sends with
    it is ignored."""
    doc_id = _doc(conn, "baddate", issued=None)
    conn.commit()
    panel = _panel(client, doc_id)
    box = _box(panel)
    assert "<form" not in box
    button = re.search(r"<button[^>]*hx-post=\"/staging/\d+/suggest\"[^>]*>", box).group(0)
    assert "form=" not in button
    guard = (ROOT / "web" / "templates" / "base.html").read_text(encoding="utf-8")
    guard = guard[guard.index('addEventListener("htmx:beforeRequest"'):]
    guard = guard[:guard.index("evt.preventDefault()")]
    assert 'elt.closest("form")' in guard and "if (!side) return;" in guard

    r = client.post(f"/staging/{doc_id}/suggest", data={"edit_validity_from": "2026-04-31"})
    assert r.status_code == 200 and len(_jobs(conn)) == 1


# --------------------------------------------------------------------------- #
# Polling, the dead reading, Read again
# --------------------------------------------------------------------------- #

def test_the_polling_line_targets_closest_not_an_id(client, conn):
    doc_id = _doc(conn, "poll")
    _job(conn, doc_id, "running")
    conn.commit()
    body = client.get(f"/staging/{doc_id}/suggest").text
    root = re.search(r'<div class="suggest-box"[^>]*>', body).group(0)
    assert f'hx-get="/staging/{doc_id}/suggest"' in root
    assert 'hx-trigger="every 2s"' in root
    assert 'hx-target="closest .suggest-box"' in root
    assert 'hx-swap="outerHTML"' in root
    src = (ROOT / "web" / "templates" / "_suggest_box.html").read_text(encoding="utf-8")
    assert 'hx-target="#' not in src


@pytest.mark.parametrize("status", ["pending", "running", "failed"])
def test_an_active_job_is_still_reading(client, conn, status):
    # `failed` is awaiting the queue's retry, not finished.
    doc_id = _doc(conn, f"active-{status}")
    _row(conn, doc_id, outcome="none", asked_at="2026-12-01 10:00+00")
    _job(conn, doc_id, status)
    conn.commit()
    text = _text(client.get(f"/staging/{doc_id}/suggest").text)
    assert "Reading the document." in text and "We could not read" not in text


def test_a_dead_reading_says_so_and_offers_read_again(client, conn):
    doc_id = _doc(conn, "dead")
    done = _job(conn, doc_id, "done", created_at="2026-12-01 10:00+00")
    _row(conn, doc_id, outcome="none", job_id=done, asked_at="2026-12-01 10:01+00")
    _job(conn, doc_id, "dead", created_at="2026-12-02 09:00+00")
    conn.commit()
    body = client.get(f"/staging/{doc_id}/suggest").text
    text = _text(body)
    assert "We could not read this document." in text
    assert "Nothing in our catalogue looks like it." not in text
    assert "Read again" in text and f'hx-post="/staging/{doc_id}/suggest"' in body
    assert "hx-trigger" not in body


def test_a_dead_job_older_than_the_answer_shows_the_answer(client, conn):
    doc_id = _doc(conn, "deadold")
    dead = _job(conn, doc_id, "dead", created_at="2026-12-01 09:00+00")
    done = _job(conn, doc_id, "done", created_at="2026-12-02 09:00+00")
    assert done > dead
    _row(conn, doc_id, outcome="none", job_id=done, asked_at="2026-12-02 09:01+00")
    conn.commit()
    text = _text(client.get(f"/staging/{doc_id}/suggest").text)
    assert "Nothing in our catalogue looks like it." in text
    assert "We could not read this document." not in text


def test_a_dead_job_with_no_answer_ever_says_so(client, conn):
    doc_id = _doc(conn, "deadonly")
    _job(conn, doc_id, "dead")
    conn.commit()
    assert "We could not read this document." in _text(client.get(f"/staging/{doc_id}/suggest").text)


def test_read_again_after_a_finished_job_enqueues_a_new_one(client, conn):
    _mfr(conn)
    _item(conn, "CH20112", "IGLA INJ. 0,9X40 CHIRANA 100KOS")
    doc_id = _doc(conn, "again")
    conn.commit()
    client.post(f"/staging/{doc_id}/suggest")
    _finish(conn, doc_id)
    _row(conn, doc_id, items=[_pick("CH20112")])
    conn.commit()
    answer = client.get(f"/staging/{doc_id}/suggest").text
    assert "Read again" in _text(answer) and f'hx-post="/staging/{doc_id}/suggest"' in answer

    client.post(f"/staging/{doc_id}/suggest")
    assert len(_jobs(conn)) == 2
    assert "Reading the document." in _text(client.get(f"/staging/{doc_id}/suggest").text)


def test_two_tabs_one_job_same_answer(client, conn):
    """Review Focus 1: the document open in two tabs, the button pressed in
    both. One job; both tabs poll to the same answer."""
    _mfr(conn)
    _item(conn, "CH20112", "IGLA INJ. 0,9X40 CHIRANA 100KOS")
    doc_id = _doc(conn, "tabs")
    conn.commit()
    tab_a = client.post(f"/staging/{doc_id}/suggest")
    tab_b = client.post(f"/staging/{doc_id}/suggest")
    assert "Reading the document." in _text(tab_a.text) and "Reading the document." in _text(tab_b.text)
    [job] = conn.execute("SELECT id FROM job WHERE type='suggest.items'").fetchall()
    _finish(conn, doc_id)
    _row(conn, doc_id, items=[_pick("CH20112", quote="0.9x40mm CH20112")], job_id=job["id"])
    conn.commit()
    a = client.get(f"/staging/{doc_id}/suggest").text
    b = client.get(f"/staging/{doc_id}/suggest").text
    assert a == b and "0.9x40mm CH20112" in a


def test_the_box_says_so_when_the_document_left_review(client, conn):
    doc_id = _doc(conn, "left")
    _job(conn, doc_id, "running")
    conn.commit()
    conn.execute("UPDATE document SET status='rejected' WHERE doc_id=%s", (doc_id,))
    conn.commit()
    body = client.get(f"/staging/{doc_id}/suggest").text
    assert "hx-trigger" not in body                      # polling stops
    assert "no longer on Review" in _text(body)


# --------------------------------------------------------------------------- #
# The answer
# --------------------------------------------------------------------------- #

def test_a_finished_reading_shows_the_answer_with_quotes(client, conn):
    _mfr(conn)
    _item(conn, "CH20112", "IGLA INJ. 0,9X40 CHIRANA 100KOS")
    doc_id = _doc(conn, "answer")
    _row(conn, doc_id, items=[_pick("CH20112", quote="0.9x40mm CH20112")],
         asked_at="2026-12-09 09:14+00")
    conn.commit()
    body = client.get(f"/staging/{doc_id}/suggest").text
    text = _text(body)
    assert "What this document covers" in text and "Sterile hypodermic needles." in text
    assert "Looks like SANOLABOR: 1 of our items" in text and "0.9x40mm CH20112" in text
    assert "IGLA INJ. 0,9X40 CHIRANA 100KOS" in text and "Article number printed" in text
    assert ("Asked by Nataša, 9 Dec 2026 10:14 · suggestions only, nothing is linked · "
            "Read again") in text
    assert "read from a scan" not in text
    assert "hx-trigger" not in body
    # The panel renders the same box straight away.
    assert "Looks like SANOLABOR: 1 of our items" in _text(_box(_panel(client, doc_id)))


@pytest.mark.parametrize("makers, headline", [
    (["SANOLABOR"], "Looks like SANOLABOR: 2 of our items"),
    (["SYBRONENDO", "KERRHAWE"], "Looks like KERRHAWE or SYBRONENDO: 2 of our items"),
    (["ORMCO", "KERRHAWE", "SYBRONENDO"], "Looks like KERRHAWE, ORMCO or SYBRONENDO: 3 of our items"),
])
def test_the_headline_leads_with_the_manufacturer(client, conn, makers, headline):
    """Denis, 2026-12-10: whose document it is comes first. Names in the order
    the groups render (sorted); two read "A or B", three "A, B or C"."""
    refs = []
    for n, maker in enumerate(makers):
        _mfr(conn, maker)
        for ref in ([f"{maker}-1", f"{maker}-2"] if len(makers) == 1 else [f"{maker}-{n}"]):
            _item(conn, ref, f"ITEM {ref}", raw=maker)
            refs.append(_pick(ref, mfr=maker))
    doc_id = _doc(conn, f"head-{len(makers)}")
    _row(conn, doc_id, items=refs)
    conn.commit()
    text = _text(client.get(f"/staging/{doc_id}/suggest").text)
    assert headline in text
    assert "look covered" not in text and "looks covered" not in text
    headings = re.findall(r'<p class="suggest-group-h"><strong>([^<]+)</strong>',
                          client.get(f"/staging/{doc_id}/suggest").text)
    assert headings == sorted(makers)


def test_basis_chips_and_the_scan_note(client, conn):
    _mfr(conn)
    for ref in ("A1", "B2", "C3"):
        _item(conn, ref, f"ITEM {ref}")
    doc_id = _doc(conn, "chips")
    _row(conn, doc_id, items=[_pick("A1", basis="printed-number"),
                              _pick("B2", basis="named", checked=False),
                              _pick("C3", basis="described")])
    conn.commit()
    body = client.get(f"/staging/{doc_id}/suggest").text
    text = _text(body)
    for chip in ("Article number printed", "Named", "Described"):
        assert chip in text
    rows = _items(body)
    scan = [r for r in rows if "B2" in r]
    assert len(scan) == 1 and "read from a scan" in _text(scan[0])
    assert sum("read from a scan" in _text(r) for r in rows) == 1


def _items(body: str) -> list[str]:
    return re.findall(r'<li class="suggest-item">.*?</li>', body, re.S)


def test_each_item_is_one_stacked_entry_with_its_evidence(client, conn):
    """The panel's middle column is about 330px wide: a four-column table cut
    the quote and the basis off on the right (browser check, fix round 1).
    Each item is one list entry, ref and name on one line, the basis chip and
    the quote on the next; no table."""
    _mfr(conn)
    _item(conn, "CH20112", "IGLA INJ. 0,9X40 CHIRANA 100KOS")
    _item(conn, "CH21112", "IGLA INJ. 0,8X40 CHIRANA L 100KOS")
    doc_id = _doc(conn, "stacked")
    _row(conn, doc_id, items=[_pick("CH20112", quote="0.9x40mm CH20112"),
                              _pick("CH21112", basis="named", quote="0.8x40mm", checked=False)])
    conn.commit()
    for body in (client.get(f"/staging/{doc_id}/suggest").text, _box(_panel(client, doc_id))):
        assert "<table" not in body
        entries = _items(body)
        assert len(entries) == 2
        for ref, chip, quote in (("CH20112", "Article number printed", "0.9x40mm CH20112"),
                                 ("CH21112", "Named", "0.8x40mm")):
            [entry] = [e for e in entries if f'<span class="ref">{ref}</span>' in e]
            head, evidence = re.findall(r"<p[^>]*>.*?</p>", entry, re.S)
            assert ref in head and "IGLA" in head
            assert chip in _text(evidence) and f"<q>{quote}</q>" in evidence
            assert evidence.index('class="pill') < evidence.index("<q>")


def test_items_are_grouped_by_manufacturer_with_one_opener_each(client, conn):
    for name in ("KERRHAWE", "SYBRONENDO"):
        _mfr(conn, name)
    _item(conn, "K1", "KERR ONE", raw="KERRHAWE")
    _item(conn, "K2", "KERR TWO", raw="KERRHAWE")
    _item(conn, "S1", "SYBRON ONE", raw="SYBRONENDO")
    doc_id = _doc(conn, "groups")
    _row(conn, doc_id, items=[_pick("S1", mfr="SYBRONENDO"), _pick("K1", mfr="KERRHAWE"),
                              _pick("K2", mfr="KERRHAWE")])
    conn.commit()
    body = client.get(f"/staging/{doc_id}/suggest").text
    openers = re.findall(r"<button[^>]*data-picker-open=[^>]*>[^<]*</button>", body)
    assert len(openers) == 2
    by_mfr = {re.search(r'data-picker-manufacturer="([^"]+)"', o).group(1): o for o in openers}
    assert set(by_mfr) == {"KERRHAWE", "SYBRONENDO"}
    for o in openers:
        assert f'data-picker-open="picker-{doc_id}"' in o
        assert f'data-picker-url="/picker/{doc_id}?suggested=1"' in o
    assert "Check these 2 items" in _text(by_mfr["KERRHAWE"])
    assert "Check this item" in _text(by_mfr["SYBRONENDO"])
    assert "Looks like KERRHAWE or SYBRONENDO: 3 of our items" in _text(body)
    assert "data-suggest-retype" not in body and "data-suggest-reject" not in body


def test_a_whole_range_document_offers_change_to_specific_items_instead(client, conn):
    _mfr(conn)
    _item(conn, "CH20112", "IGLA")
    doc_id = _doc(conn, "range", scope="manufacturer")
    _row(conn, doc_id, items=[_pick("CH20112")])
    conn.commit()
    for body in (client.get(f"/staging/{doc_id}/suggest").text, _box(_panel(client, doc_id))):
        assert "data-picker-open" not in body
        button = re.search(r"<button[^>]*data-suggest-retype[^>]*>([^<]*)</button>", body)
        assert button and button.group(1).strip() == "Change to specific items"


def test_nothing_found_offers_the_reject_shortcut(client, conn):
    doc_id = _doc(conn, "none")
    _row(conn, doc_id, outcome="none", covers="A washer-disinfector.")
    conn.commit()
    body = client.get(f"/staging/{doc_id}/suggest").text
    text = _text(body)
    assert "Nothing in our catalogue looks like it." in text
    note = "Reading the document found nothing in our catalogue."
    assert f'the note "{note}" filled in' in text
    assert "Suggest items found nothing" not in text
    assert len(note) <= REJECT_NOTE_MAX
    button = re.search(r"<button[^>]*data-suggest-reject[^>]*>([^<]*)</button>", body)
    assert button and button.group(1).strip() == "Reject: not one of our items"
    assert "data-picker-open" not in body and "data-suggest-mfr" not in body


def test_cannot_tell_offers_no_reject(client, conn):
    doc_id = _doc(conn, "cannot")
    _row(conn, doc_id, outcome="cannot-tell", covers="Instruments for dental units.")
    conn.commit()
    body = client.get(f"/staging/{doc_id}/suggest").text
    assert "We cannot tell which items." in _text(body)
    assert "data-suggest-reject" not in body and "data-picker-open" not in body


@pytest.mark.parametrize("covers", [None, "The document could not be read."])
def test_an_unreadable_answer_offers_read_again(client, conn, covers):
    """An `unreadable` row is a model answer we could not use, or a permanent
    failure (archive missing, PDF that will not open, request refused) stored
    with a fixed covers line. Both read the same; the covers line is not shown."""
    doc_id = _doc(conn, "unread")
    _row(conn, doc_id, outcome="unreadable", covers=covers)
    conn.commit()
    body = client.get(f"/staging/{doc_id}/suggest").text
    text = _text(body)
    assert "We could not read this document." in text
    assert "came back in a form" not in text
    assert "Read again" in text and "What this document covers" not in text
    assert "could not be read" not in text


def test_an_opener_only_for_a_manufacturer_the_picker_accepts(client, conn):
    """The picker opens only on a manufacturer it offers (`_picker_mfr_options`:
    one with a `manufacturer` row). A group under a bare BC code, or a name
    nothing holds, renders without a "Check these" button."""
    _mfr(conn)
    _item(conn, "CH20112", "IGLA INJ. 0,9X40 CHIRANA 100KOS")
    _item(conn, "Q1", "BARE CODE ITEM", raw="777")
    doc_id = _doc(conn, "opener")
    _row(conn, doc_id, items=[_pick("CH20112"), _pick("Q1", mfr="777"),
                              _pick("G1", mfr="GHOST")])
    conn.commit()
    for body in (client.get(f"/staging/{doc_id}/suggest").text, _box(_panel(client, doc_id))):
        openers = re.findall(r"<button[^>]*data-picker-open=[^>]*>", body)
        assert [re.search(r'data-picker-manufacturer="([^"]+)"', o).group(1)
                for o in openers] == [M]
        headings = re.findall(r'<p class="suggest-group-h"><strong>([^<]+)</strong>', body)
        assert sorted(headings) == ["777", "GHOST", M]


def test_choose_manufacturer_only_where_the_panel_has_the_select(client, conn):
    """`data-suggest-mfr` sets `select[data-mfr-picker]`, which the panel draws
    only on a whole-range document with no confirmed manufacturer
    (`_staging_doc_detail.html`, `row.is_mfr_binding and not
    row.manufacturer_confirmed`)."""
    _mfr(conn, "WOODPECKER")
    _item(conn, "W1", "WOODPECKER TIP", raw="WOODPECKER")
    binding = _doc(conn, "bind", scope="manufacturer")
    group = _doc(conn, "grp")
    for doc_id in (binding, group):
        _row(conn, doc_id, outcome="cannot-tell", items=[_pick("W1", mfr="WOODPECKER")])
    conn.commit()

    panel = _panel(client, binding)
    assert "data-mfr-picker" in panel
    for body in (_box(panel), client.get(f"/staging/{binding}/suggest").text):
        button = re.search(r'<button[^>]*data-suggest-mfr="([^"]+)"[^>]*>([^<]*)</button>', body)
        assert button and button.group(1) == "WOODPECKER"
        assert button.group(2).strip() == "Choose WOODPECKER below"

    panel = _panel(client, group)
    assert "data-mfr-picker" not in panel
    assert "data-suggest-mfr" not in _box(panel)
    assert "data-suggest-mfr" not in client.get(f"/staging/{group}/suggest").text


def test_the_panel_still_holds_exactly_one_reject_form(client, conn):
    doc_id = _doc(conn, "onereject")
    _row(conn, doc_id, outcome="none")
    conn.commit()
    panel = _panel(client, doc_id)
    assert "data-suggest-reject" in panel
    assert len(re.findall(r'<form class="reject-form"', panel)) == 1
    assert "reject-form" not in _box(panel)


# --------------------------------------------------------------------------- #
# The web image has no PDF or model library (pip install .[web])
# --------------------------------------------------------------------------- #

def _imports(path: pathlib.Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
            names.update(f"{node.module}.{a.name}" for a in node.names)
    return names


def test_item_suggestions_imports_no_pdf_or_model_library():
    names = _imports(ROOT / "app" / "item_suggestions.py")
    banned = ("pymupdf", "fitz", "anthropic", "app.suggest_items", "app.handlers")
    assert not [n for n in names if n.split(".")[0] in banned or n.startswith(banned)]


def test_the_web_app_reads_suggestions_through_the_light_module():
    names = _imports(ROOT / "web" / "app.py")
    assert "app.item_suggestions" in names
    assert not [n for n in names if n.startswith(("app.suggest_items", "app.handlers.suggest_items"))]


# --------------------------------------------------------------------------- #
# The browser shortcuts (web/static/suggest.js) lean on these contracts
# --------------------------------------------------------------------------- #

SUGGEST_JS = ROOT / "web" / "static" / "suggest.js"


def test_the_reject_shortcut_names_an_existing_reason_and_a_note_that_fits():
    from web.app import REJECT_REASONS
    js = SUGGEST_JS.read_text(encoding="utf-8")
    note = "Reading the document found nothing in our catalogue."
    assert "Not one of our items" in REJECT_REASONS
    assert f'"Not one of our items"' in js
    assert f'"{note}"' in js
    assert len(note) <= REJECT_NOTE_MAX


def _js_function(src: str, name: str) -> str:
    start = src.index(f"function {name}(")
    depth = 0
    for i, ch in enumerate(src[start:], start):
        depth += {"{": 1, "}": -1}.get(ch, 0)
        if ch == "}" and depth == 0:
            return src[start:i + 1]
    raise AssertionError(f"{name} is not closed")


def test_choose_x_below_clears_a_filter_that_hides_x_first():
    """base.html's type-to-filter box REMOVES non-matching options from the
    manufacturer select. Setting `select.value` to a removed name selects
    nothing, and base.html's change handler then reads `.dataset` off no
    option. The shortcut clears that box through its own input handler first,
    and does nothing if the name is still not an option."""
    base = (ROOT / "web" / "templates" / "base.html").read_text(encoding="utf-8")
    # The contract the script leans on: the box sits right before the select,
    # holds one search input, and an empty value puts every option back.
    assert 'box.className = "select-filter";' in base
    assert 'input.type = "search";' in base
    assert "select.parentNode.insertBefore(box, select);" in base
    assert 'input.addEventListener("input"' in base
    assert "if (!q || o === picked" in base

    fn = _js_function(SUGGEST_JS.read_text(encoding="utf-8"), "manufacturer")
    clear = fn.index('dispatchEvent(new Event("input"')
    assert "select-filter" in fn[:clear] and 'value = ""' in fn[:clear]
    set_value = fn.index("select.value = name")
    assert clear < set_value
    # The value is set only once the option is known to exist, after the clear.
    guard = fn.rindex("hasOption(select, name)", 0, set_value)
    assert clear < guard < set_value
    assert fn.index('dispatchEvent(new Event("change"') > set_value


def test_the_panel_has_the_reject_form_parts_the_script_fills(client, conn):
    doc_id = _doc(conn, "rejparts")
    _row(conn, doc_id, outcome="none")
    conn.commit()
    panel = _panel(client, doc_id)
    form = panel[panel.index('<form class="reject-form"'):]
    form = form[:form.index("</form>")]
    assert 'value="Not one of our items"' in form
    assert 'name="reason_note"' in form
    assert 'type="submit" name="decision" value="reject"' in form


def test_the_retype_form_has_the_group_scope_and_its_check_button(client, conn):
    doc_id = _doc(conn, "retparts", scope="manufacturer")
    _row(conn, doc_id, items=[_pick("X1")])
    conn.commit()
    panel = _panel(client, doc_id)
    form = panel[panel.index('<form class="retype-form"'):]
    form = form[:form.index("</form>")]
    assert re.search(r'<select[^>]*name="coverage_scope"', form)
    assert 'value="group"' in form
    assert re.search(r'<button type="submit">Check what changes</button>', form)


def test_the_retype_shortcut_is_not_offered_on_a_specific_items_document(client, conn):
    _mfr(conn)
    _item(conn, "CH20112", "IGLA")
    doc_id = _doc(conn, "grpdoc")
    _row(conn, doc_id, items=[_pick("CH20112")])
    conn.commit()
    assert "data-suggest-retype" not in client.get(f"/staging/{doc_id}/suggest").text


def test_base_loads_the_shortcut_script_deferred():
    base = (ROOT / "web" / "templates" / "base.html").read_text(encoding="utf-8")
    assert re.search(r"<script src=\"\{\{ static_url\('suggest\.js'\) \}\}\" defer></script>", base)
