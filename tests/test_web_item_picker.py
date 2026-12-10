"""The Review item picker over HTTP (spec §3, §4, §5.1)."""
from __future__ import annotations

import html
import re

import pytest
from fastapi.testclient import TestClient

from app.config import Web
from tests.conftest import TEST_API_URL
from web.app import create_app

M = "STRAUMANN"


@pytest.fixture
def client(test_db_url, tmp_path):
    return TestClient(create_app(Web(api_database_url=TEST_API_URL, imports_dir=str(tmp_path))))


def _text(markup: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", markup))).strip()


def _mfr(conn, name=M, raw=None):
    conn.execute("INSERT INTO manufacturer (canonical_name) VALUES (%s) ON CONFLICT DO NOTHING", (name,))
    conn.execute("INSERT INTO manufacturer_alias (raw_name, canonical_name, source) "
                 "VALUES (%s,%s,'vendor-master') ON CONFLICT (raw_name) DO NOTHING", (raw or name, name))


def _item(conn, ref, name, raw=M):
    conn.execute("INSERT INTO item_mirror (item_ref, name, manufacturer_raw, md_flag, catalogue, "
                 "mirror_rev, updated_at) VALUES (%s,%s,%s,NULL,'LJ',1,now())", (ref, name, raw))


def _doc(conn, key, *, status="staged", scope="group", canonical=M, issued="2026-04-01"):
    return conn.execute(
        "INSERT INTO document (type, regulation, coverage_scope, content_hash, archive_url, status, "
        "validity_from, canonical_manufacturer) VALUES ('IFU','MDR',%s,%s,%s,%s,%s,%s) "
        "RETURNING doc_id",
        (scope, f"wip-{key}", f"file:///archive/{key}__varibase.pdf", status, issued, canonical),
    ).fetchone()["doc_id"]


def _jobs(conn):
    return conn.execute("SELECT payload, dedupe_key FROM job WHERE type='gate.apply' ORDER BY id").fetchall()


def test_the_picker_opens_locked_on_the_documents_manufacturer(client, conn):
    _mfr(conn)
    _item(conn, "010.6042", "NC VARIOBASE FOR CROWN AS")
    doc_id = _doc(conn, "lock")
    conn.commit()
    text = _text(client.get(f"/picker/{doc_id}").text)
    assert f"Manufacturer: {M} locked, from the document. Only its items can be found." in text
    assert "Done" in text and "Cancel" in text


def test_the_picker_asks_for_a_manufacturer_when_the_document_has_none(client, conn):
    _mfr(conn)
    _item(conn, "010.6042", "NC VARIOBASE")
    doc_id = _doc(conn, "nomfr", canonical=None)
    conn.commit()
    body = client.get(f"/picker/{doc_id}").text
    assert "Which manufacturer made these items?" in _text(body)
    assert 'name="q"' not in body          # no search before a choice
    chosen = _text(client.get(f"/picker/{doc_id}", params={"manufacturer": M}).text)
    assert f"Manufacturer: {M} chosen by you." in chosen


def test_a_whole_range_document_has_no_picker(client, conn):
    _mfr(conn)
    doc_id = _doc(conn, "range", scope="manufacturer")
    conn.commit()
    assert client.get(f"/picker/{doc_id}").status_code == 404


def test_results_search_and_cap(client, conn):
    _mfr(conn)
    for n in range(205):
        _item(conn, f"V{n:04d}", f"VARIOBASE {n}")
    doc_id = _doc(conn, "cap")
    conn.commit()
    text = _text(client.get(f"/picker/{doc_id}/results",
                            params={"manufacturer": M, "q": "variobase"}).text)
    assert "205 items match. Showing the closest 200; use a narrower word." in text


def test_a_number_search_lists_nearby_numbers_without_tick_all(client, conn):
    _mfr(conn)
    for n in range(1, 31):
        _item(conn, f"100.{n:03d}", f"PART {n}")
    doc_id = _doc(conn, "near")
    conn.commit()
    body = client.get(f"/picker/{doc_id}/results", params={"manufacturer": M, "q": "100.015"}).text
    text = _text(body)
    assert '1 item number contains "100.015".' in text
    assert "Nearby item numbers" in text and "100.005" in text and "100.025" in text
    nearby = body[body.index("Nearby item numbers"):]
    assert "data-picker-tick-all" not in nearby


def _refused(conn, doc_id, ref="R1"):
    _item(conn, ref, f"VARIOBASE {ref}")
    conn.execute("INSERT INTO item_document (item_ref, doc_id, match_basis, status) "
                 "VALUES (%s, %s, 'name-family', 'rejected')", (ref, doc_id))


def test_a_refused_row_can_be_ticked_on_purpose(client, conn):
    _mfr(conn)
    doc_id = _doc(conn, "ref")
    _refused(conn, doc_id)
    conn.commit()
    body = client.get(f"/picker/{doc_id}/results", params={"manufacturer": M, "q": "variobase"}).text
    tag = re.search(r'<input type="checkbox" data-pick="R1"[^>]*>', body).group(0)
    assert "data-refused" in tag and "disabled" not in tag
    assert "Refused earlier" in body


def test_only_the_refused_row_is_marked_for_tick_all(client, conn):
    _mfr(conn)
    _item(conn, "A1", "VARIOBASE A")
    _item(conn, "A2", "VARIOBASE B")
    doc_id = _doc(conn, "ref-all")
    _refused(conn, doc_id)
    conn.commit()
    body = client.get(f"/picker/{doc_id}/results", params={"manufacturer": M, "q": "variobase"}).text
    assert re.findall(r'data-pick="([^"]+)"[^>]*data-refused', body) == ["R1"]


def test_the_script_skips_refused_rows_in_tick_all():
    with open("web/static/item_picker.js", encoding="utf-8") as f:
        script = f.read()
    assert script.count('input[data-pick]:not(:disabled):not([data-refused])') == 2


def test_the_script_opens_on_the_openers_own_manufacturer():
    """The suggestion's "Check these items" carries data-picker-manufacturer;
    open() must use it (not the one Done kept) and join it to a URL that
    already has ?suggested=1 with "&", never a second "?"."""
    with open("web/static/item_picker.js", encoding="utf-8") as f:
        script = f.read()
    assert "btn.dataset.pickerManufacturer || (kept ? kept.value : \"\")" in script
    assert 'owners.set(d, mfr);' in script
    assert 'url += (url.indexOf("?") < 0 ? "?" : "&") + "manufacturer=" + encodeURIComponent(mfr);' in script


def test_approve_with_reopen_enqueues_it(client, conn):
    _mfr(conn)
    doc_id = _doc(conn, "re-appr")
    _refused(conn, doc_id)
    conn.commit()
    r = client.post(f"/staging/{doc_id}/apply",
                    data={"decision": "approve", "items": ["R1"], "reopen": ["R1"]})
    assert r.status_code == 200
    (job,) = _jobs(conn)
    assert job["payload"]["items"] == ["R1"] and job["payload"]["reopen"] == ["R1"]


def test_add_items_with_reopen_enqueues_it(client, conn):
    _mfr(conn)
    doc_id = _doc(conn, "re-add", status="production")
    _refused(conn, doc_id)
    conn.commit()
    r = client.post(f"/documents/{doc_id}/items", data={"items": ["R1"], "reopen": ["R1"]})
    assert r.status_code == 200
    (job,) = _jobs(conn)
    assert job["payload"]["reopen"] == ["R1"]


def test_a_refused_item_without_reopen_is_refused(client, conn):
    _mfr(conn)
    doc_id = _doc(conn, "re-no")
    _refused(conn, doc_id)
    conn.commit()
    r = client.post(f"/staging/{doc_id}/apply", data={"decision": "approve", "items": ["R1"]})
    assert r.status_code == 422 and _jobs(conn) == []
    assert "refused earlier" in _text(r.text)


def test_the_manufacturer_param_cannot_unlock_a_locked_picker(client, conn):
    _mfr(conn)
    _mfr(conn, "OTHER")
    _item(conn, "X1", "VARIOBASE X", raw="OTHER")
    doc_id = _doc(conn, "unlock")
    conn.commit()
    r = client.get(f"/picker/{doc_id}/results", params={"manufacturer": "OTHER", "q": "variobase"})
    assert r.status_code == 200
    assert "X1" not in r.text


def test_approve_with_items_enqueues_them(client, conn):
    _mfr(conn)
    _item(conn, "A1", "VARIOBASE A")
    _item(conn, "A2", "VARIOBASE B")
    doc_id = _doc(conn, "appr")
    conn.commit()
    r = client.post(f"/staging/{doc_id}/apply",
                    data={"decision": "approve", "items": ["A2", "A1", "A2"]})
    assert r.status_code == 200
    (job,) = _jobs(conn)
    assert job["payload"]["items"] == ["A1", "A2"]
    assert "manufacturer" not in job["payload"]           # the document's own is locked


def test_approve_with_items_sends_the_chosen_manufacturer_when_the_document_has_none(client, conn):
    _mfr(conn)
    _item(conn, "A1", "VARIOBASE A")
    doc_id = _doc(conn, "chosen", canonical=None)
    conn.commit()
    client.post(f"/staging/{doc_id}/apply",
                data={"decision": "approve", "items": ["A1"], "manufacturer": M})
    (job,) = _jobs(conn)
    assert job["payload"]["manufacturer"] == M


@pytest.mark.parametrize("case", ["other", "refused", "range", "nomfr", "conflict", "unknown"])
def test_a_bad_tick_set_is_refused_and_nothing_is_enqueued(client, conn, case):
    _mfr(conn)
    _mfr(conn, "OTHER")
    _item(conn, "A1", "VARIOBASE A")
    _item(conn, "X1", "VARIOBASE X", raw="OTHER")
    doc_id = _doc(conn, f"bad-{case}",
                  scope="manufacturer" if case == "range" else "group",
                  canonical=None if case == "nomfr" else M)
    data = {"decision": "approve", "items": ["A1"]}
    if case == "other":
        data["items"] = ["X1"]
    if case == "unknown":
        data["items"] = ["GONE"]
    if case == "refused":
        conn.execute("INSERT INTO item_document (item_ref, doc_id, match_basis, status) "
                     "VALUES ('A1', %s, 'name-family', 'rejected')", (doc_id,))
    if case == "conflict":
        data["manufacturer"] = "OTHER"
    conn.commit()
    r = client.post(f"/staging/{doc_id}/apply", data=data)
    assert r.status_code == 422
    assert "Nothing was changed." in _text(r.text)
    assert _jobs(conn) == []


def test_reject_carries_no_items(client, conn):
    _mfr(conn)
    _item(conn, "A1", "VARIOBASE A")
    doc_id = _doc(conn, "rej")
    conn.commit()
    client.post(f"/staging/{doc_id}/apply",
                data={"decision": "reject", "reason": "Other", "items": ["A1"]})
    (job,) = _jobs(conn)
    assert "items" not in job["payload"]


def test_the_summary_follows_the_ticks_and_relabels_approve(client, conn):
    _mfr(conn)
    _item(conn, "A1", "VARIOBASE A")
    _item(conn, "A2", "VARIOBASE B")
    doc_id = _doc(conn, "sum")
    old = _doc(conn, "older-ifu", status="production", issued="2021-03-02")
    conn.execute("INSERT INTO item_document (item_ref, doc_id, match_basis, status) "
                 "VALUES ('A1', %s, 'ref-list', 'production')", (old,))
    conn.commit()
    body = client.get(f"/picker/{doc_id}/summary",
                      params={"manufacturer": M, "items": ["A1", "A2"]}).text
    text = _text(body)
    assert "Approving publishes it for these 2 items" in text
    assert "1 of them already holds an IFU (1 older); this one is added beside it." in text
    assert re.search(rf'<button[^>]*id="approve-{doc_id}"[^>]*hx-swap-oob="true"', body)
    assert "Approve for these 2 items" in text


def test_add_items_enqueues_with_a_key_per_item_set(client, conn):
    _mfr(conn)
    for ref in ("A1", "A2"):
        _item(conn, ref, f"VARIOBASE {ref}")
    doc_id = _doc(conn, "add", status="production")
    conn.commit()
    client.post(f"/documents/{doc_id}/items", data={"items": ["A1"]})
    client.post(f"/documents/{doc_id}/items", data={"items": ["A2"]})   # a second batch, still queued
    client.post(f"/documents/{doc_id}/items", data={"items": ["A1"]})   # the same batch again
    jobs = _jobs(conn)
    assert [j["payload"]["items"] for j in jobs] == [["A1"], ["A2"]]
    assert all(j["payload"]["decision"] == "add-items" for j in jobs)
    assert len({j["dedupe_key"] for j in jobs}) == 2


def test_add_items_refuses_a_document_on_review(client, conn):
    _mfr(conn)
    _item(conn, "A1", "VARIOBASE A")
    doc_id = _doc(conn, "addstaged")
    conn.commit()
    r = client.post(f"/documents/{doc_id}/items", data={"items": ["A1"]})
    assert r.status_code == 422 and _jobs(conn) == []


def test_add_items_accepts_a_filed_document(client, conn):
    _mfr(conn)
    _item(conn, "A1", "VARIOBASE A")
    doc_id = _doc(conn, "addfiled", status="filed")
    conn.commit()
    r = client.post(f"/documents/{doc_id}/items", data={"items": ["A1"]})
    assert r.status_code == 200
    assert [j["payload"]["decision"] for j in _jobs(conn)] == ["add-items"]


def test_add_items_refuses_a_filed_document_with_no_issue_date(client, conn):
    _mfr(conn)
    _item(conn, "A1", "VARIOBASE A")
    doc_id = _doc(conn, "addfiled-nodate", status="filed", issued=None)
    conn.commit()
    r = client.post(f"/documents/{doc_id}/items", data={"items": ["A1"]})
    assert r.status_code == 422 and "no issue date" in _text(r.text) and _jobs(conn) == []


def test_a_filed_document_offers_add_items(client, conn):
    _mfr(conn)
    doc_id = _doc(conn, "page-filed", status="filed")
    conn.commit()
    page = client.get(f"/documents/{doc_id}").text
    assert "Add items this document covers" in _text(page)
    assert "Add these 0 items" in _text(client.get(f"/picker/{doc_id}").text)


# --- taking an item off on Review (spec 2026-11-09 §5.1) ------------------------

def _linked(conn, doc_id, ref, status="staged", basis="ref-list", name=None):
    _item(conn, ref, name or f"VARIOBASE {ref}")
    conn.execute("INSERT INTO item_document (item_ref, doc_id, match_basis, status) "
                 "VALUES (%s, %s, %s, %s::link_status)", (ref, doc_id, basis, status))


def test_approve_with_remove_enqueues_it(client, conn):
    _mfr(conn)
    doc_id = _doc(conn, "rm")
    _linked(conn, doc_id, "A1"); _linked(conn, doc_id, "A2")
    conn.commit()
    r = client.post(f"/staging/{doc_id}/apply", data={"decision": "approve", "remove": ["A1", "A1"]})
    assert r.status_code == 200
    (job,) = _jobs(conn)
    assert job["payload"]["remove"] == ["A1"]
    assert job["dedupe_key"] == f"apply:{doc_id}:approve"


@pytest.mark.parametrize("case", ["no-link", "also-ticked", "not-on-review"])
def test_a_bad_remove_is_refused_and_nothing_is_enqueued(client, conn, case):
    _mfr(conn)
    doc_id = _doc(conn, f"bad-{case}", status="production" if case == "not-on-review" else "staged")
    _linked(conn, doc_id, "A1")
    conn.commit()
    data = {"decision": "approve", "remove": ["A9" if case == "no-link" else "A1"]}
    if case == "also-ticked":
        data["items"] = ["A1"]
    r = client.post(f"/staging/{doc_id}/apply", data=data)
    assert r.status_code == 422
    assert "Nothing was changed." in _text(r.text)
    assert _jobs(conn) == []


def test_the_summary_moves_a_removed_item_and_recounts(client, conn):
    _mfr(conn)
    doc_id = _doc(conn, "moved")
    _linked(conn, doc_id, "A1"); _linked(conn, doc_id, "A2")
    conn.commit()
    body = client.get(f"/picker/{doc_id}/summary", params={"remove": ["A1"]}).text
    text = _text(body)
    assert "Approving publishes it for this item" in text
    assert "Will not count (1)" in text
    assert "A later re-read of this document will not link them again." in text
    assert 'data-undo="A1"' in body and 'data-remove="A1"' not in body
    assert 'data-remove="A2"' in body
    assert "Approve for this item" in text


def test_remove_is_offered_only_on_what_approve_publishes(client, conn):
    _mfr(conn)
    doc_id = _doc(conn, "offer")
    _linked(conn, doc_id, "A1")
    _linked(conn, doc_id, "W1", basis="fetch-context")
    whole = _doc(conn, "offer-whole", scope="manufacturer")
    _linked(conn, whole, "A3")
    conn.commit()
    body = client.get(f"/staging/{doc_id}/detail").text
    assert 'data-remove="A1"' in body and 'data-remove="W1"' not in body
    assert f'id="picker-removed-{doc_id}"' in body
    assert "data-remove=" not in client.get(f"/staging/{whole}/detail").text


def test_removing_everything_reads_as_no_items(client, conn):
    _mfr(conn)
    doc_id = _doc(conn, "all-gone")
    _linked(conn, doc_id, "A1")
    conn.commit()
    body = client.get(f"/picker/{doc_id}/summary", params={"remove": ["A1"]}).text
    text = _text(body)
    assert "Nothing links it to an item yet" in text
    assert "Will not count (1)" in text
    assert "Approve for" not in text


def test_a_ticked_item_is_tagged_and_has_no_remove(client, conn):
    _mfr(conn)
    doc_id = _doc(conn, "tick-rm")
    _linked(conn, doc_id, "A1")
    _item(conn, "T1", "VARIOBASE T")
    conn.commit()
    body = client.get(f"/picker/{doc_id}/summary",
                      params={"manufacturer": M, "items": ["T1"], "remove": ["A1"]}).text
    text = _text(body)
    assert "you chose" in text
    assert 'data-remove="T1"' not in body
    assert "Approving publishes it for this item" in text
    assert "Will not count (1)" in text


def test_a_slashed_item_number_survives_the_summary(client, conn):
    _mfr(conn)
    doc_id = _doc(conn, "slash")
    _linked(conn, doc_id, "AB/1 2")
    conn.commit()
    body = client.get(f"/picker/{doc_id}/summary", params={"remove": ["AB/1 2"]}).text
    assert 'data-undo="AB/1 2"' in body
    assert "Will not count (1)" in _text(body)


def test_the_summary_says_when_the_document_left_review(client, conn):
    _mfr(conn)
    doc_id = _doc(conn, "gone", status="production")
    _linked(conn, doc_id, "A1", status="production")
    conn.commit()
    r = client.get(f"/picker/{doc_id}/summary", params={"remove": ["A1"]})
    assert r.status_code == 404 and "no longer on Review" in r.text


# --- taking an item off a published document (spec 2026-11-09 §5.2) ------------

def _ask(client, doc_id, ref="A1", row="3", **extra):
    return client.post(f"/links/{doc_id}/decide",
                       data={"item_ref": ref, "decision": "remove-link", "row": row, **extra})


def _published(conn, key, ref="A1", **kw):
    _mfr(conn)
    doc_id = _doc(conn, key, status="production", **kw)
    _linked(conn, doc_id, ref, status="production")
    return doc_id


def test_remove_link_first_step_asks_and_writes_nothing(client, conn):
    doc_id = _published(conn, "ask")
    conn.commit()
    r = _ask(client, doc_id)
    text = _text(r.text)
    assert r.status_code == 200
    assert "Remove A1 from this document?" in text and "Yes, remove A1" in text
    assert f'hx-target="#link-slot-{doc_id}-3"' in r.text
    assert _jobs(conn) == []


def test_remove_link_warns_only_when_it_is_the_last(client, conn):
    doc_id = _published(conn, "last")
    conn.commit()
    assert "A1 will have no IFU left." in _text(_ask(client, doc_id).text)

    other = _doc(conn, "last-other", status="production")
    conn.execute("INSERT INTO item_document (item_ref, doc_id, match_basis, status) "
                 "VALUES ('A1', %s, 'manual', 'production')", (other,))
    conn.commit()
    assert "will have no IFU left" not in _text(_ask(client, doc_id).text)


def test_remove_link_with_confirm_enqueues_and_clears_the_button(client, conn):
    doc_id = _published(conn, "yes")
    conn.commit()
    r = _ask(client, doc_id, confirm="1")
    assert r.status_code == 200
    (job,) = _jobs(conn)
    assert job["dedupe_key"] == f"apply:{doc_id}:A1:remove-link"
    assert job["payload"]["decision"] == "remove-link" and job["payload"]["item_ref"] == "A1"
    assert re.search(rf'id="link-cell-{doc_id}-3"[^>]*hx-swap-oob="innerHTML"', r.text)


def test_remove_link_target_is_the_row_not_the_item_number(client, conn):
    doc_id = _published(conn, "slash-pub", ref="AB/1 2")
    conn.commit()
    r = _ask(client, doc_id, ref="AB/1 2")
    assert r.status_code == 200
    assert "Yes, remove AB/1 2" in _text(r.text)
    assert all("AB/1" not in t for t in re.findall(r'hx-target="([^"]+)"', r.text))


@pytest.mark.parametrize("confirm", ["", "1"])
@pytest.mark.parametrize("case", ["already-refused", "doc-on-review", "whole-range", "no-link"])
def test_remove_link_is_refused_on_a_stale_page(client, conn, case, confirm):
    _mfr(conn)
    doc_id = _doc(conn, f"stale-{case}-{confirm}",
                  status="staged" if case == "doc-on-review" else "production",
                  scope="manufacturer" if case == "whole-range" else "group")
    if case != "no-link":
        _linked(conn, doc_id, "A1", status="rejected" if case == "already-refused" else "production",
                basis="mfr-scope" if case == "whole-range" else "ref-list")
    conn.commit()
    r = _ask(client, doc_id, confirm=confirm)
    assert r.status_code == 422 and "Nothing was changed." in _text(r.text)
    assert _jobs(conn) == []


def test_remove_link_needs_a_row_number(client, conn):
    doc_id = _published(conn, "norow")
    conn.commit()
    assert _ask(client, doc_id, row="x'y").status_code == 422
    assert _jobs(conn) == []


def test_covered_items_shows_actions(client, conn):
    doc_id = _published(conn, "page")
    _linked(conn, doc_id, "A2", status="rejected")
    _linked(conn, doc_id, "A3", status="staged", basis="fetch-context")
    conn.commit()
    body = client.get(f"/documents/{doc_id}").text
    assert 'value="remove-link"' in body
    assert f'id="link-slot-{doc_id}-1"' in body
    assert 'value="reopen-link"' in body and 'value="confirm-link"' in body


def test_the_covered_items_heading_leaves_out_refused_rows(client, conn):
    doc_id = _published(conn, "heading")
    _linked(conn, doc_id, "A2")
    _linked(conn, doc_id, "A3", status="rejected")
    conn.commit()
    assert "Covered items (2)" in _text(client.get(f"/documents/{doc_id}").text)


def test_the_items_page_does_not_count_a_refused_link_as_replaced(client, conn):
    _mfr(conn)
    doc_id = _doc(conn, "replaced", status="superseded")
    _linked(conn, doc_id, "SUP1", status="rejected")
    conn.commit()
    body = client.get("/items", params={"q": "SUP1"}).text
    assert re.search(r"<td>0</td>\s*<td>0</td>\s*<td>0</td>", body)


def test_a_whole_range_document_has_no_remove(client, conn):
    doc_id = _published(conn, "page-whole", scope="manufacturer")
    conn.commit()
    body = client.get(f"/documents/{doc_id}").text
    assert 'value="remove-link"' not in body and "link-slot-" not in body


def test_the_review_panel_offers_the_picker_only_for_specific_items(client, conn):
    _mfr(conn)
    group_doc = _doc(conn, "panel-g")
    range_doc = _doc(conn, "panel-r", scope="manufacturer")
    conn.commit()
    g = client.get(f"/staging/{group_doc}/detail").text
    assert "Find items this document covers" in _text(g)
    assert f'id="picker-items-{group_doc}"' in g and f'id="approve-{group_doc}"' in g
    assert "Find items this document covers" not in _text(client.get(f"/staging/{range_doc}/detail").text)


def test_the_page_loads_the_picker_script(client, conn):
    assert "item_picker.js" in client.get("/staging").text


def test_a_published_document_offers_add_items(client, conn):
    _mfr(conn)
    pub = _doc(conn, "page-pub", status="production")
    rng = _doc(conn, "page-rng", status="production", scope="manufacturer")
    conn.commit()
    page = client.get(f"/documents/{pub}").text
    assert "Add items this document covers" in _text(page)
    assert f'data-picker-url="/picker/{pub}"' in page
    assert "Add items this document covers" not in _text(client.get(f"/documents/{rng}").text)
    body = _text(client.get(f"/picker/{pub}").text)
    assert "Add these 0 items" in body and "Done" not in body


def test_a_manufacturer_gate_would_refuse_is_not_offered_or_accepted(client, conn):
    """Final review: `_mfr_binding_options` lists a bare BC code that has no
    `manufacturer` row; GATE (`_bindable_manufacturer`) refuses it, so the
    picker must neither offer nor accept it."""
    _mfr(conn)
    _item(conn, "A1", "VARIOBASE A")
    _item(conn, "B1", "VARIOBASE B", raw="BARECODE")       # no manufacturer row, no alias
    doc_id = _doc(conn, "bare", canonical=None)
    conn.commit()
    body = client.get(f"/picker/{doc_id}").text
    assert 'value="BARECODE"' not in body and f'value="{M}"' in body
    assert "Which manufacturer made these items?" in _text(
        client.get(f"/picker/{doc_id}", params={"manufacturer": "BARECODE"}).text)
    r = client.post(f"/staging/{doc_id}/apply",
                    data={"decision": "approve", "items": ["B1"], "manufacturer": "BARECODE"})
    assert r.status_code == 422 and _jobs(conn) == []


def test_approve_is_refused_until_a_date_is_entered(client, conn):
    _mfr(conn)
    doc_id = _doc(conn, "web-nodate", issued=None)
    conn.commit()
    r = client.post(f"/staging/{doc_id}/apply", data={"decision": "approve"})
    assert r.status_code == 422 and "Nothing was changed." in _text(r.text)
    assert _jobs(conn) == []
    ok = client.post(f"/staging/{doc_id}/apply", data={
        "decision": "approve", "edit_validity_from": "2026-04-01",
        "edit_baseline": '{"validity_from": ""}'})
    assert ok.status_code == 200 and len(_jobs(conn)) == 1


def test_the_refusal_says_a_typed_date_may_not_be_real(client, conn):
    # A browser date field holding 31.04 sends nothing, so a reviewer who typed
    # a date was told the document "states no issue date" (Nataša, doc 1502).
    _mfr(conn)
    doc_id = _doc(conn, "web-baddate", issued=None)
    conn.commit()
    r = client.post(f"/staging/{doc_id}/apply", data={
        "decision": "approve", "edit_validity_from": "",
        "edit_baseline": '{"validity_from": ""}'})
    assert r.status_code == 422 and "check that it is a real date" in _text(r.text)
    assert _jobs(conn) == []


def test_the_date_fields_are_checked_before_sending(client, conn):
    # The browser check names the field (`data-date-check`); base.html stops
    # the request while a date field holds a day the calendar has not got.
    _mfr(conn)
    doc_id = _doc(conn, "web-datecheck", issued=None)
    conn.commit()
    html = client.get(f"/staging/{doc_id}/detail").text
    assert 'name="edit_validity_from"' in html and 'data-date-check="Issued"' in html
    assert 'data-date-check="Valid until"' in html


def test_the_panel_says_the_date_is_needed(client, conn):
    _mfr(conn)
    doc_id = _doc(conn, "web-fact", issued=None)
    conn.commit()
    assert "Not stated. Enter it before approving." in _text(client.get(f"/staging/{doc_id}/detail").text)


def _bc_brands(conn, canonical, codes_names):
    """The Chemichl shape: one legal entity owning BC codes whose BC names are
    brand labels (10127 MIYO, 10128 JENSEN)."""
    mid = conn.execute("INSERT INTO manufacturer (canonical_name) VALUES (%s) "
                       "ON CONFLICT (canonical_name) DO UPDATE SET canonical_name=EXCLUDED.canonical_name "
                       "RETURNING id", (canonical,)).fetchone()["id"]
    for code, name in codes_names:
        conn.execute("INSERT INTO vendor_master (code_source, code, name, import_batch) "
                     "VALUES ('LJ',%s,%s,'t')", (code, name))
        conn.execute("INSERT INTO manufacturer_bc_code (code_source, code, manufacturer_id, source) "
                     "VALUES ('LJ',%s,%s,'playbook')", (code, mid))
        conn.execute("INSERT INTO manufacturer_alias (raw_name, canonical_name, source) "
                     "VALUES (%s,%s,'playbook') ON CONFLICT (raw_name) DO NOTHING", (code, canonical))
        _item(conn, f"{code}-1", f"{name} ITEM", raw=code)


def test_the_item_picker_names_the_bc_brands_of_a_legal_manufacturer(client, conn):
    """Natasa, 2026-11-05: MIYO / JENSEN were "not selectable" because the list
    shows only the legal name, Chemichl AG. The BC names ride along in the
    label (which the select filter searches); the value stays the legal name."""
    _bc_brands(conn, "Chemichl AG", [("10127", "MIYO"), ("10128", "JENSEN")])
    _mfr(conn)                                    # STRAUMANN: no BC name differs
    _item(conn, "010.6042", "NC VARIOBASE")
    doc_id = _doc(conn, "brands", canonical=None)
    conn.commit()
    body = client.get(f"/picker/{doc_id}").text
    assert re.search(r'<option value="Chemichl AG">\s*Chemichl AG · BC: JENSEN, MIYO\s*</option>', body)
    assert re.search(rf'<option value="{M}">\s*{M}\s*</option>', body)


def test_the_whole_range_picker_finds_a_manufacturer_by_its_bc_name(client, conn):
    from tests.fixtures import seed_ui

    _bc_brands(conn, "Chemichl AG", [("10127", "MIYO"), ("10128", "JENSEN")])
    doc_id = seed_ui.seed_document(
        conn, content_hash="h-brands-range", archive_url="/archive/h-brands-range.pdf",
        doc_type="EC", regulation="MDR", coverage_scope="manufacturer")
    seed_ui.seed_manual_task(conn, kind="gate-manual", doc_id=doc_id,
                             payload={"route": "mfr-binding", "manufacturer": "Unknown Name"})
    conn.commit()
    body = client.get(f"/staging/{doc_id}/detail").text
    assert 'data-search="Chemichl AG JENSEN MIYO"' in body
    assert "Chemichl AG · BC: JENSEN, MIYO (0 medical-device items)" in _text(body)


def test_remove_link_is_offered_on_a_superseded_document_that_still_answers(client, conn):
    _mfr(conn)
    doc_id = _doc(conn, "sup-rm", status="superseded")
    _linked(conn, doc_id, "A1", status="production")
    conn.commit()
    r = _ask(client, doc_id)
    assert r.status_code == 200
    assert "Yes, remove A1" in _text(r.text)


def test_remove_link_counts_an_older_document_as_left(client, conn):
    """Under per-item currency the older document takes over: the item is not
    left without one."""
    doc_id = _published(conn, "newer-one")
    older = _doc(conn, "older-one", status="production", issued="2020-01-01")
    conn.execute("INSERT INTO item_document (item_ref, doc_id, match_basis, status) "
                 "VALUES ('A1', %s, 'manual', 'production')", (older,))
    conn.commit()
    assert "will have no IFU left" not in _text(_ask(client, doc_id).text)


def test_picker_search_offers_listing_brand_items(client, conn, monkeypatch):
    """A Woodpecker document can be given Komet's ENFILL (spec 2026-11-13 § 4.6)."""
    from app import subcontractors
    from app.playbooks import Playbook
    monkeypatch.setattr(subcontractors, "_loaded", lambda playbooks: (
        Playbook(slug="komet", manufacturer="KOMETX", subcontractors=("WOODPECKERX",)),))
    _mfr(conn, "KOMETX", "077X")
    _mfr(conn, "WOODPECKERX", "430X")
    _item(conn, "000 ENFILL", "ENFILL", raw="077X")
    doc_id = _doc(conn, "wp-enfill", canonical="WOODPECKERX")
    conn.commit()
    text = _text(client.get(f"/picker/{doc_id}/results",
                            params={"manufacturer": "WOODPECKERX", "q": "enfill"}).text)
    assert "000 ENFILL" in text


# --------------------------------------------------------------------------- #
# A subcontractor's document on Review (spec 2026-11-13 § 4.6)
# --------------------------------------------------------------------------- #
CERT_SENTENCE = ("Sure Dent Corporation is a known subcontractor of KOMETW. A subcontractor's "
                 "certificate cannot cover all of KOMETW. Change type to specific items, then "
                 "tick the items Sure Dent Corporation makes.")
DECL_SENTENCE = ("Sure Dent Corporation is a known subcontractor of KOMETW. "
                 "Check the ticked items and approve.")


@pytest.fixture
def kometw(monkeypatch):
    from app import subcontractors
    from app.playbooks import Playbook
    monkeypatch.setattr(subcontractors, "_loaded", lambda playbooks: (
        Playbook(slug="kometw", manufacturer="KOMETW", subcontractors=("Sure Dent Corporation",)),))


def _sub_doc(conn, key, *, scope, doc_type):
    _mfr(conn, "KOMETW", "977W")
    doc_id = _doc(conn, key, scope=scope, canonical="KOMETW")
    conn.execute("UPDATE document SET type=%s WHERE doc_id=%s", (doc_type, doc_id))
    conn.execute(
        "INSERT INTO evidence (doc_id, field, value, archive_url, page, verbatim, tier, "
        "model_id, confidence, extracted_at, extract_rev) VALUES "
        "(%s,'manufacturer','Sure Dent Corporation','file:///a.pdf',1,'Sure Dent Corporation',"
        "'T1','m',0.95,now(),1)", (doc_id,))
    return doc_id


def test_review_shows_subcontractor_reason_certificate(client, conn, kometw):
    doc_id = _sub_doc(conn, "sub-cert", scope="manufacturer", doc_type="EC")
    conn.commit()
    text = _text(client.get(f"/staging/{doc_id}/detail").text)
    assert CERT_SENTENCE in text
    assert "Approve for all" not in text
    assert "Change type..." in text


def test_review_shows_subcontractor_reason_declaration(client, conn, kometw):
    doc_id = _sub_doc(conn, "sub-decl", scope="group", doc_type="DoC")
    conn.commit()
    text = _text(client.get(f"/staging/{doc_id}/detail").text)
    assert DECL_SENTENCE in text


def test_apply_bind_manufacturer_refused_with_reason(client, conn, kometw):
    doc_id = _sub_doc(conn, "sub-bind", scope="manufacturer", doc_type="EC")
    conn.commit()
    resp = client.post(f"/staging/{doc_id}/apply",
                       data={"decided_by": "user:natasa", "decision": "bind-manufacturer",
                             "manufacturer": "KOMETW", "confirm": "1"})
    assert resp.status_code == 422
    assert "known subcontractor of KOMETW" in _text(resp.text)
    assert "Nothing was changed." in _text(resp.text)
    assert _jobs(conn) == []


def test_subcontractor_flag_explanations():
    from web.app import FLAG_EXPLANATIONS, REASON_CODE_CHIP
    assert FLAG_EXPLANATIONS["subcontractor"] == (
        "Made by a subcontractor of the brand, so nothing was published by itself")
    assert FLAG_EXPLANATIONS["issuer-not-brand"] == (
        "Printed by another company than the brand it was found for, so it was not "
        "bound to that brand's whole range")
    assert REASON_CODE_CHIP["subcontractor"] == "manufacturer"
    assert REASON_CODE_CHIP["issuer-not-brand"] == "manufacturer"


def test_review_own_brand_maker_under_its_own_name_has_no_subcontractor_reason(
        client, conn, monkeypatch):
    """Final review C3: KOMETW lists SHOFUW, but a Shofu document stored under
    SHOFUW is Shofu's own; its whole-range button is not hidden."""
    from app import subcontractors
    from app.playbooks import Playbook
    monkeypatch.setattr(subcontractors, "_loaded", lambda playbooks: (
        Playbook(slug="kometw", manufacturer="KOMETW", subcontractors=("SHOFUW",)),
        Playbook(slug="shofuw", manufacturer="SHOFUW")))
    _mfr(conn, "KOMETW", "977W")
    _mfr(conn, "SHOFUW", "175W")
    _mfr(conn, "SHOFUW", "SHOFU INC.")
    doc_id = _doc(conn, "shofu-own", scope="manufacturer", canonical="SHOFUW")
    conn.execute("UPDATE document SET type='EC' WHERE doc_id=%s", (doc_id,))
    conn.execute(
        "INSERT INTO evidence (doc_id, field, value, archive_url, page, verbatim, tier, "
        "model_id, confidence, extracted_at, extract_rev) VALUES "
        "(%s,'manufacturer','SHOFU INC.','file:///a.pdf',1,'SHOFU INC.','T1','m',0.95,now(),1)",
        (doc_id,))
    conn.commit()
    text = _text(client.get(f"/staging/{doc_id}/detail").text)
    assert "known subcontractor" not in text
    assert "Not for the whole range" not in text


def test_review_subcontractor_reason_keeps_the_other_reason(client, conn, kometw):
    """Final review I1: the subcontractor sentence leads, another reason stays."""
    from web.app import FLAG_EXPLANATIONS
    doc_id = _sub_doc(conn, "sub-older", scope="group", doc_type="DoC")
    conn.execute("INSERT INTO manual_task (kind, doc_id, status, payload) VALUES "
                 "('gate-manual', %s, 'open', %s)",
                 (doc_id, '{"flags": ["subcontractor", "older-than-current"]}'))
    conn.commit()
    text = _text(client.get(f"/staging/{doc_id}/detail").text)
    assert DECL_SENTENCE in text
    assert FLAG_EXPLANATIONS["older-than-current"] in text


def test_review_subcontractor_certificate_promises_no_whole_range(client, conn, kometw):
    """A whole-range task on a subcontractor's certificate: the panel neither
    says it covers the whole range nor counts the brand's items (found by
    rendering the panel, 2026-11-16)."""
    from tests.fixtures import seed_ui
    from web.app import MFR_BINDING_REASON
    doc_id = _sub_doc(conn, "sub-cert-task", scope="manufacturer", doc_type="EC")
    seed_ui.seed_item(conn, "KW-1", name="bur", manufacturer_raw="977W", md_flag=True)
    seed_ui.seed_manual_task(conn, kind="gate-manual", doc_id=doc_id, payload={
        "route": "mfr-binding", "manufacturer": "KOMETW", "flags": ["subcontractor"]})
    conn.commit()
    text = _text(client.get(f"/staging/{doc_id}/detail").text)
    assert CERT_SENTENCE in text
    assert MFR_BINDING_REASON not in text
    assert "makes it count for" not in text
    assert "Approve for all" not in text


# --- a filed document close to BC numbers (2026-11-13, web/filed_matches.py) ---

def _prints(conn, doc_id, refs):
    import json
    conn.execute(
        "INSERT INTO evidence (doc_id, field, value, archive_url, page, verbatim, tier, "
        "  confidence, extracted_at) VALUES (%s,'ref_list',%s,'/a.pdf',1,'refs','T1',0.9,now())",
        (doc_id, json.dumps(refs)))


def _close_doc(conn, key, **kw):
    _mfr(conn)
    _item(conn, "UP-9331", "CORD BLACK")
    _item(conn, "UP-9332", "CORD YELLOW")
    _item(conn, "X-1", "UNRELATED")
    doc_id = _doc(conn, key, status="filed", **kw)
    _prints(conn, doc_id, ["9331", "9332"])
    conn.commit()
    return doc_id


def test_a_filed_documents_page_shows_the_close_items(client, conn):
    doc_id = _close_doc(conn, "close-page")
    page = client.get(f"/documents/{doc_id}").text
    box = re.search(r'<div class="match-box[^"]*" id="filed-match">.*?(?=<button)', page, re.S)
    assert box, "no close-items box on the page"
    text = _text(box.group(0))
    assert "Close to a Business Central number" in text and "Number differs by a prefix" in text
    assert "UP- 9331 CORD BLACK" in text and "UP- 9332 CORD YELLOW" in text
    assert "UNRELATED" not in text
    assert "The picker below lists these 2 first. Nothing is ticked for you." in text
    # above the way in, not below it
    assert page.index('id="filed-match"') < page.index("Add items this document covers")


def test_a_filed_documents_page_explains_a_suffix(client, conn):
    _mfr(conn)
    _item(conn, "135.113", "TITANIUM BASE")
    doc_id = _doc(conn, "close-suffix", status="filed")
    _prints(conn, doc_id, ["135.113-ET"])
    live = _doc(conn, "close-suffix-live", status="production")
    conn.execute("INSERT INTO item_document (item_ref, doc_id, match_basis, status) "
                 "VALUES ('135.113', %s, 'ref-item', 'production')", (live,))
    conn.commit()
    page = client.get(f"/documents/{doc_id}").text
    box = _text(re.search(r'<div class="match-box[^"]*" id="filed-match">.*?(?=<button)', page, re.S).group(0))
    assert "Number differs by a suffix" in box
    assert "with letters added at the end, or the other way round" in box
    assert "can be a different product" in box
    assert "135.113 TITANIUM BASE already covered" in box
    body = client.get(f"/picker/{doc_id}").text
    assert '<strong>135.113</strong>-ET' in body and 'data-pick="135.113"' in body
    assert 'match-grp-suffix' in body


def test_a_published_documents_page_has_no_close_items_box(client, conn):
    _mfr(conn)
    doc_id = _doc(conn, "close-published", status="production")
    _item(conn, "UP-9331", "CORD BLACK")
    _prints(conn, doc_id, ["9331"])
    conn.commit()
    assert 'id="filed-match"' not in client.get(f"/documents/{doc_id}").text


def test_the_picker_lists_the_close_items_first_and_unticked(client, conn):
    doc_id = _close_doc(conn, "close-picker")
    body = client.get(f"/picker/{doc_id}").text
    head = body.index("Close to a number this document prints")
    assert head < body.index('id="picker-results-')
    section = body[head:body.index('id="picker-results-')]
    assert re.findall(r'data-pick="([^"]+)"', section) == ["UP-9331", "UP-9332"]
    assert " checked" not in section
    assert "Tick all 2" in _text(section)
    assert "data-blocked" not in body


def test_the_picker_blocks_add_on_a_filed_document_with_no_issue_date(client, conn):
    doc_id = _close_doc(conn, "close-undated", issued=None)
    body = client.get(f"/picker/{doc_id}").text
    assert re.search(r"<button[^>]*data-picker-add[^>]*data-blocked", body)
    assert "This document states no issue date" in _text(body)
    page = _text(client.get(f"/documents/{doc_id}").text)
    assert "This document states no issue date" in page


# --------------------------------------------------------------------------- #
# 2026-11-16: published items first on a document; "Made by" on an item
# --------------------------------------------------------------------------- #
def test_covered_items_lists_published_first_and_folds_the_rejected(client, conn):
    _mfr(conn)
    for ref in ("A-REJ", "B-PUB", "C-REJ", "D-PUB"):
        _item(conn, ref, ref)
    doc_id = _doc(conn, "fold", status="production")
    for ref, status in (("A-REJ", "rejected"), ("B-PUB", "production"),
                        ("C-REJ", "rejected"), ("D-PUB", "production")):
        conn.execute("INSERT INTO item_document (item_ref, doc_id, match_basis, status) "
                     "VALUES (%s,%s,'manual',%s)", (ref, doc_id, status))
    conn.commit()
    text = _text(client.get(f"/documents/{doc_id}").text)
    assert "Covered items (2)" in text
    assert text.index("B-PUB") < text.index("D-PUB") < text.index("2 rejected") < text.index("A-REJ")
    assert text.index("A-REJ") < text.index("C-REJ")


def test_item_page_says_who_makes_it(client, conn, kometw):
    _mfr(conn, "KOMETW", "977W")
    _item(conn, "000 GPPR06 025", "Procodile points", raw="977W")
    doc_id = _sub_doc(conn, "made-by", scope="group", doc_type="DoC")
    conn.execute("UPDATE document SET status='production' WHERE doc_id=%s", (doc_id,))
    conn.execute("INSERT INTO item_document (item_ref, doc_id, match_basis, status) "
                 "VALUES ('000 GPPR06 025',%s,'manual','production')", (doc_id,))
    conn.commit()
    text = _text(client.get("/items/000 GPPR06 025").text)
    assert f"Made by Sure Dent Corporation · known subcontractor of KOMETW, from document #{doc_id}" in text


def test_item_page_has_no_made_by_row_for_an_ordinary_item(client, conn):
    _mfr(conn)
    _item(conn, "ORD-1", "ordinary")
    conn.commit()
    assert "Made by" not in _text(client.get("/items/ORD-1").text)


# --------------------------------------------------------------------------- #
# The picker starts on the brand a subcontractor makes for (2026-11-17, doc 390)
# --------------------------------------------------------------------------- #
def _printed(conn, doc_id, value, *, tier="T2", verbatim=None):
    conn.execute(
        "INSERT INTO evidence (doc_id, field, value, archive_url, page, verbatim, tier, "
        "model_id, confidence, extracted_at, extract_rev) VALUES "
        "(%s,'manufacturer',%s,'file:///a.pdf',1,%s,%s,'m',0.95,now(),1)",
        (doc_id, value, verbatim or value, tier))


def test_the_picker_starts_on_the_brand_a_subcontractor_makes_for(client, conn, kometw):
    _mfr(conn, "KOMETW", "977W")
    _item(conn, "000 BCS1 000", "BIOSEAL 2G", raw="977W")
    doc_id = _doc(conn, "meta", canonical=None)
    _printed(conn, doc_id, "Sure Dent Corporation")
    conn.commit()
    body = client.get(f"/picker/{doc_id}").text
    text = _text(body)
    assert ("Manufacturer: KOMETW Sure Dent Corporation, named on the document, "
            "is a known subcontractor of KOMETW. Only KOMETW's items can be found.") in text
    assert 'name="q"' in body
    assert 'value="KOMETW" data-picker-manufacturer' in body
    assert "000 BCS1 000" in _text(client.get(
        f"/picker/{doc_id}/results", params={"manufacturer": "KOMETW", "q": "bioseal"}).text)


def test_change_on_a_subcontractor_default_offers_the_full_list(client, conn, kometw):
    _mfr(conn, "KOMETW", "977W")
    _item(conn, "000 BCS1 000", "BIOSEAL 2G", raw="977W")
    doc_id = _doc(conn, "meta-change", canonical=None)
    _printed(conn, doc_id, "Sure Dent Corporation")
    conn.commit()
    body = client.get(f"/picker/{doc_id}").text
    assert f'hx-get="/picker/{doc_id}?choose=1"' in body
    chooser = _text(client.get(f"/picker/{doc_id}", params={"choose": "1"}).text)
    assert "Which manufacturer made these items?" in chooser


def test_a_maker_in_its_own_right_gets_no_brand_default(client, conn, monkeypatch):
    """Shofu's own document stays Shofu's although KOMET lists SHOFU."""
    from app import subcontractors
    from app.playbooks import Playbook
    monkeypatch.setattr(subcontractors, "_loaded", lambda playbooks: (
        Playbook(slug="kometw", manufacturer="KOMETW", subcontractors=("SHOFUW",)),))
    _mfr(conn, "KOMETW", "977W")
    _mfr(conn, "SHOFUW", "SHOFUW")
    _item(conn, "000 BCS1 000", "BIOSEAL 2G", raw="977W")
    doc_id = _doc(conn, "shofu", canonical=None)
    _printed(conn, doc_id, "SHOFUW")
    conn.commit()
    text = _text(client.get(f"/picker/{doc_id}").text)
    assert "Which manufacturer made these items?" in text
    assert "known subcontractor" not in text


def test_t0_playbook_identity_does_not_pick_the_brand(client, conn, kometw):
    """Only the document's own readings name its maker (as `made_by`)."""
    _mfr(conn, "KOMETW", "977W")
    _item(conn, "000 BCS1 000", "BIOSEAL 2G", raw="977W")
    doc_id = _doc(conn, "t0-only", canonical=None)
    _printed(conn, doc_id, "Sure Dent Corporation", tier="T0",
             verbatim="playbook identity: Sure Dent Corporation")
    conn.commit()
    assert "Which manufacturer made these items?" in _text(client.get(f"/picker/{doc_id}").text)


# --- the suggested group from a stored suggest-items answer --------------------

def _suggest(conn, doc_id, items, outcome="found"):
    import json
    conn.execute(
        "INSERT INTO item_suggestion (doc_id, asked_by, model_id, outcome, covers, items, "
        "shortlist_size, dropped) VALUES (%s,'Natasa','claude-haiku-5-5',%s,'Needles.',%s,12,'{}')",
        (doc_id, outcome, json.dumps(items)))


def _pick(ref, *, mfr=M, basis="printed-number", quote=None, checked=True):
    return {"item_ref": ref, "manufacturer": mfr, "basis": basis,
            "quote": quote or f"REF {ref}", "checked": checked}


def _suggested_group(body: str) -> str:
    assert "Suggested from reading the document" in body
    start = body.index("Suggested from reading the document")
    return body[start:body.index("picker-results-", start)]


def test_the_suggested_group_lists_only_the_chosen_manufacturers_items_unticked(client, conn):
    _mfr(conn)
    _mfr(conn, "OTHER")
    _item(conn, "CH2", "NEEDLE B")
    _item(conn, "CH1", "NEEDLE A")
    _item(conn, "OT1", "OTHER NEEDLE", raw="OTHER")
    doc_id = _doc(conn, "sugg", canonical=None)
    _suggest(conn, doc_id, [_pick("CH2", basis="named", checked=False), _pick("CH1"),
                            _pick("OT1", mfr="OTHER"), _pick("GONE")])
    conn.commit()
    body = client.get(f"/picker/{doc_id}", params={"manufacturer": M, "suggested": 1}).text
    grp = _suggested_group(body)
    assert re.findall(r'data-pick="([^"]+)"', grp) == ["CH1", "CH2"]
    assert "OT1" not in grp and "GONE" not in grp
    assert "checked" not in re.sub(r"aria-label", "", " ".join(re.findall(r"<input[^>]*>", grp)))
    text = _text(grp)
    assert "Article number printed" in text and "REF CH1" in text
    assert "Named, read from a scan" in text
    assert "Tick all 2" in text
    assert body.index("Suggested from reading the document") < body.index('class="picker-results"')


def test_an_item_both_suggested_and_found_by_search_has_one_tick_state(client, conn):
    _mfr(conn)
    _item(conn, "CH20112", "VARIOBASE NEEDLE")
    doc_id = _doc(conn, "both")
    _suggest(conn, doc_id, [_pick("CH20112")])
    conn.commit()
    body = client.get(f"/picker/{doc_id}", params={"suggested": 1}).text
    assert body.count('data-pick="CH20112"') == 2
    assert not re.search(r'data-pick="CH20112"[^>]*\bchecked', body)


def test_without_suggested_the_picker_is_unchanged(client, conn):
    _mfr(conn)
    _item(conn, "CH1", "NEEDLE A")
    doc_id = _doc(conn, "plain")
    _suggest(conn, doc_id, [_pick("CH1")])
    conn.commit()
    plain = client.get(f"/picker/{doc_id}").text
    assert "Suggested from reading the document" not in plain
    other = client.get(f"/picker/{doc_id}", params={"suggested": 0}).text
    assert plain == other
    # a reading that found nothing adds no group either
    _suggest(conn, doc_id, [_pick("CH1")], outcome="none")
    conn.commit()
    assert "Suggested from reading the document" not in client.get(
        f"/picker/{doc_id}", params={"suggested": 1}).text


def test_a_suggested_item_refused_earlier_cannot_be_ticked(client, conn):
    _mfr(conn)
    doc_id = _doc(conn, "sugg-ref")
    _refused(conn, doc_id, "R1")
    _suggest(conn, doc_id, [_pick("R1")])
    conn.commit()
    body = client.get(f"/picker/{doc_id}", params={"suggested": 1}).text
    grp = _suggested_group(body)
    tag = re.search(r'<input type="checkbox" data-pick="R1"[^>]*>', grp).group(0)
    # exactly as the search rows render a refused item
    assert "data-refused" in tag and "checked" not in tag
    assert "Refused earlier" in grp
