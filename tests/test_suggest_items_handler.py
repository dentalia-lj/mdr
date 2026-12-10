"""The `suggest.items` handler: read a Review document, store suggested items.

See docs/dev/handlers.md § suggest.items. The model is never called: every test passes a
stub client whose `messages.create` returns a canned message. The archive file
is a real small PDF under `tmp_path`, with `storage.local_root` pointed there.
"""

from __future__ import annotations

import base64
import json
from types import SimpleNamespace

import anthropic
import httpx
import pymupdf
import pytest

from app.config import load_config
from app.handlers.suggest_items import handle_suggest_items
from app.item_suggestions import latest_suggestion


# --------------------------------------------------------------------------- #
# Seeding
# --------------------------------------------------------------------------- #

@pytest.fixture
def imports(tmp_path_factory):
    return tmp_path_factory.mktemp("imports")


@pytest.fixture
def root(tmp_path, monkeypatch, imports):
    monkeypatch.setenv("STORAGE_LOCAL_ROOT", str(tmp_path))
    monkeypatch.setenv("WEB_IMPORTS_DIR", str(imports))
    monkeypatch.delenv("STORAGE_BASE_URL", raising=False)
    monkeypatch.setenv("SUGGEST_MAX_PAGES", "6")
    return tmp_path


def _pdf(path, pages: list[str]):
    path.parent.mkdir(parents=True, exist_ok=True)
    with pymupdf.open() as doc:
        for text in pages:
            page = doc.new_page()
            if text:
                page.insert_text((72, 72), text)
        doc.save(str(path))
    return path


def _maker(conn, canonical, code):
    conn.execute("INSERT INTO manufacturer (canonical_name) VALUES (%s) "
                 "ON CONFLICT DO NOTHING", (canonical,))
    conn.execute("INSERT INTO manufacturer_alias (raw_name, canonical_name, source) "
                 "VALUES (%s,%s,'vendor-master') ON CONFLICT DO NOTHING", (code, canonical))


def _item(conn, ref, code, name, *, mfr_ref=None):
    conn.execute(
        "INSERT INTO item_mirror (item_ref, name, manufacturer_raw, mfr_ref, md_flag, "
        "catalogue, updated_at) VALUES (%s,%s,%s,%s,true,'LJ',now())",
        (ref, name, code, mfr_ref))


def _doc(conn, archive_url, *, key="a", status="staged", canonical=None, source_url=None):
    return conn.execute(
        "INSERT INTO document (type, regulation, coverage_scope, content_hash, archive_url, "
        "status, canonical_manufacturer, source_url) "
        "VALUES ('DoC','MDR','group',%s,%s,%s,%s,%s) RETURNING doc_id",
        (f"hash-{key}", archive_url, status, canonical, source_url),
    ).fetchone()["doc_id"]


def _filed_under(conn, doc_id, folder, name="doc.pdf"):
    h = conn.execute("SELECT content_hash FROM document WHERE doc_id=%s",
                     (doc_id,)).fetchone()["content_hash"]
    conn.execute("INSERT INTO fetch_log (url_normalized, content_hash, source) "
                 "VALUES (%s,%s,'backfill')", (f"/imports/dentalia-web/{folder}/{name}", h))


def _printed(conn, doc_id, value, archive_url):
    conn.execute(
        "INSERT INTO evidence (doc_id, field, value, archive_url, page, verbatim, tier, "
        "model_id, confidence, extracted_at) "
        "VALUES (%s,'manufacturer',%s,%s,1,%s,'T1','m',0.9,now())",
        (doc_id, value, archive_url, value))


def _job(doc_id, asked_by="natasa", job_id=4242):
    return {"id": job_id, "type": "suggest.items",
            "payload": {"doc_id": doc_id, "asked_by": asked_by}}


def _counts(conn, *tables):
    return {t: conn.execute(f"SELECT count(*) AS n FROM {t}").fetchone()["n"] for t in tables}


class _Stub:
    """A client whose `messages.create` records the request and answers `text`
    after a thinking block, as Haiku 5.5 does."""

    def __init__(self, text, *, usage=(1200, 300), on_call=None):
        self.calls: list[dict] = []
        self._text = text
        self._usage = usage
        self._on_call = on_call
        self.messages = self

    def create(self, **params):
        self.calls.append(params)
        if self._on_call:
            self._on_call()
        return SimpleNamespace(
            content=[SimpleNamespace(type="thinking", thinking="let me look"),
                     SimpleNamespace(type="text", text=self._text)],
            usage=SimpleNamespace(input_tokens=self._usage[0], output_tokens=self._usage[1],
                                  cache_read_input_tokens=None,
                                  cache_creation_input_tokens=None))


class _MustNotBeCalled:
    @property
    def messages(self):
        raise AssertionError("the model must not be called")


def _answer(outcome="found", items=(), covers="injection needles"):
    return json.dumps({"covers": covers, "outcome": outcome, "items": list(items)})


def _sent_pdf(stub) -> pymupdf.Document:
    [call] = stub.calls
    block = call["messages"][0]["content"][0]
    assert block["type"] == "document"
    return pymupdf.open(stream=base64.b64decode(block["source"]["data"]), filetype="pdf")


def _prompt(stub) -> str:
    [call] = stub.calls
    return call["messages"][0]["content"][1]["text"]


@pytest.fixture
def chirana(conn, root):
    """A staged document with no manufacturer, filed under SANOLABOR, whose
    text layer prints CH20112."""
    _maker(conn, "SANOLABOR", "312")
    _item(conn, "CH20112", "312", "IGLA INJ. 0,9X40 CHIRANA")
    _item(conn, "25215", "312", "KOMPRESA NETKANA")
    path = _pdf(root / "SANOLABOR" / "doc" / "abc__chirana.pdf",
                ["Declaration of conformity", "Injection needle REF CH20112 0,9 x 40"])
    doc_id = _doc(conn, path.as_uri())
    _filed_under(conn, doc_id, "SANOLABOR")
    return doc_id


# --------------------------------------------------------------------------- #
# The handler
# --------------------------------------------------------------------------- #

def test_writes_one_suggestion_and_nothing_else(conn, chirana):
    before = _counts(conn, "document", "item_document", "evidence", "job")
    stub = _Stub(_answer(items=[{"item_ref": "CH20112", "basis": "printed-number",
                                 "quote": "REF CH20112"}]))
    r = handle_suggest_items(conn, _job(chirana), client=stub)

    assert _counts(conn, "document", "item_document", "evidence", "job") == before
    assert _counts(conn, "item_suggestion") == {"item_suggestion": 1}
    row = latest_suggestion(conn, chirana)
    assert row["outcome"] == "found" and row["covers"] == "injection needles"
    assert row["items"] == [{"item_ref": "CH20112", "manufacturer": "SANOLABOR",
                             "basis": "printed-number", "quote": "REF CH20112",
                             "checked": True}]
    assert row["asked_by"] == "natasa" and row["job_id"] == 4242
    assert row["model_id"] == load_config().models.suggest
    assert row["shortlist_size"] == 2
    assert r["counts"]["suggestions_written"] == 1
    assert r["counts"]["items_kept"] == 1


def test_the_folder_is_the_supplier_the_model_is_told(conn, chirana):
    stub = _Stub(_answer(outcome="none"))
    handle_suggest_items(conn, _job(chirana), client=stub)
    prompt = _prompt(stub)
    assert 'filed it under its supplier "SANOLABOR"' in prompt
    assert "CH20112 | IGLA INJ. 0,9X40 CHIRANA" in prompt
    assert stub.calls[0]["model"] == load_config().models.suggest


def test_the_printed_manufacturer_comes_from_the_documents_evidence(conn, chirana):
    _printed(conn, chirana, "Chirana T. Injecta", "file:///x.pdf")
    stub = _Stub(_answer(outcome="none"))
    handle_suggest_items(conn, _job(chirana), client=stub)
    assert 'names "Chirana T. Injecta" as its manufacturer' in _prompt(stub)


def test_a_document_no_longer_on_review_is_not_read(conn, root):
    path = _pdf(root / "x.pdf", ["text"])
    doc_id = _doc(conn, path.as_uri(), status="production")
    r = handle_suggest_items(conn, _job(doc_id), client=_MustNotBeCalled())
    assert r["counts"]["skipped_not_staged"] == 1
    assert latest_suggestion(conn, doc_id) is None


def test_a_document_with_a_manufacturer_is_not_read(conn, root):
    _maker(conn, "SANOLABOR", "312")
    path = _pdf(root / "x.pdf", ["text"])
    doc_id = _doc(conn, path.as_uri(), canonical="SANOLABOR")
    r = handle_suggest_items(conn, _job(doc_id), client=_MustNotBeCalled())
    assert r["counts"]["skipped_not_staged"] == 1
    assert latest_suggestion(conn, doc_id) is None


def test_a_document_decided_while_the_model_reads_gets_no_row(conn, chirana):
    def approve():
        conn.execute("UPDATE document SET status='production' WHERE doc_id=%s", (chirana,))
    stub = _Stub(_answer(outcome="none"), on_call=approve)
    r = handle_suggest_items(conn, _job(chirana), client=stub)
    assert r["counts"]["skipped_not_staged"] == 1
    assert latest_suggestion(conn, chirana) is None


UNREADABLE = "The document could not be read."


def _assert_unreadable(conn, doc_id, r, kind, *, shortlist_size=0):
    """A permanent failure stores an `unreadable` row with the fixed covers
    line and returns: a dead job would page and file a manual task on every
    Read again, for a button that only helps a person."""
    row = latest_suggestion(conn, doc_id)
    assert row["outcome"] == "unreadable" and row["covers"] == UNREADABLE
    assert row["items"] == [] and row["shortlist_size"] == shortlist_size
    assert row["model_id"] == load_config().models.suggest
    assert r["counts"][f"unreadable_{kind}"] == 1
    assert r["counts"]["suggestions_written"] == 1


def test_a_missing_archive_file_stores_unreadable(conn, root):
    doc_id = _doc(conn, (root / "gone" / "missing.pdf").as_uri())
    r = handle_suggest_items(conn, _job(doc_id), client=_MustNotBeCalled())
    _assert_unreadable(conn, doc_id, r, "archive")


def test_an_archive_url_that_is_not_a_local_file_stores_unreadable(conn, root):
    doc_id = _doc(conn, "https://example.org/x.pdf")
    r = handle_suggest_items(conn, _job(doc_id), client=_MustNotBeCalled())
    _assert_unreadable(conn, doc_id, r, "archive")


def test_an_archive_path_outside_the_root_is_refused(conn, root, tmp_path_factory):
    outside = _pdf(tmp_path_factory.mktemp("elsewhere") / "x.pdf", ["text"])
    doc_id = _doc(conn, str(outside))
    r = handle_suggest_items(conn, _job(doc_id), client=_MustNotBeCalled())
    _assert_unreadable(conn, doc_id, r, "archive")
    escape = _doc(conn, str(root / ".." / outside.parent.name / "x.pdf"), key="b")
    r = handle_suggest_items(conn, _job(escape), client=_MustNotBeCalled())
    _assert_unreadable(conn, escape, r, "archive")


def test_a_pdf_that_will_not_open_stores_unreadable(conn, root):
    path = root / "broken.pdf"
    path.write_bytes(b"%PDF-1.4 this is not a pdf at all")
    doc_id = _doc(conn, path.as_uri())
    r = handle_suggest_items(conn, _job(doc_id), client=_MustNotBeCalled())
    _assert_unreadable(conn, doc_id, r, "pdf")


def test_an_empty_archive_file_stores_unreadable(conn, root):
    path = root / "empty.pdf"
    path.write_bytes(b"")
    doc_id = _doc(conn, path.as_uri())
    r = handle_suggest_items(conn, _job(doc_id), client=_MustNotBeCalled())
    _assert_unreadable(conn, doc_id, r, "pdf")


def _api_request():
    return httpx.Request("POST", "https://api.anthropic.com/v1/messages")


class _Raises:
    """A client whose `messages.create` raises `exc`."""

    def __init__(self, exc):
        self._exc = exc
        self.messages = self

    def create(self, **params):
        raise self._exc


def _status_error(cls, code):
    return cls("refused", response=httpx.Response(code, request=_api_request()), body=None)


@pytest.mark.parametrize("cls, code", [
    (anthropic.BadRequestError, 400),
    (anthropic.RequestTooLargeError, 413),
])
def test_a_request_the_api_refuses_stores_unreadable(conn, chirana, cls, code):
    r = handle_suggest_items(conn, _job(chirana), client=_Raises(_status_error(cls, code)))
    _assert_unreadable(conn, chirana, r, "request", shortlist_size=2)
    assert latest_suggestion(conn, chirana)["usage"] is None


@pytest.mark.parametrize("exc", [
    anthropic.APIConnectionError(request=_api_request()),
    anthropic.APITimeoutError(request=_api_request()),
    _status_error(anthropic.InternalServerError, 500),
    _status_error(anthropic.RateLimitError, 429),
], ids=["connection", "timeout", "server", "rate-limit"])
def test_a_transient_api_failure_still_raises_for_a_retry(conn, chirana, exc):
    with pytest.raises(type(exc)):
        handle_suggest_items(conn, _job(chirana), client=_Raises(exc))
    assert latest_suggestion(conn, chirana) is None


def test_a_file_under_the_imports_root_is_read(conn, root, imports):
    path = _pdf(imports / "dentalia-web" / "SANOLABOR" / "chirana.pdf", ["Injection needle"])
    doc_id = _doc(conn, str(path))
    handle_suggest_items(conn, _job(doc_id), client=_Stub(_answer(outcome="cannot-tell")))
    assert latest_suggestion(conn, doc_id)["outcome"] == "cannot-tell"


def test_a_file_outside_both_roots_is_refused(conn, root, imports, tmp_path_factory):
    outside = _pdf(tmp_path_factory.mktemp("neither") / "x.pdf", ["text"])
    doc_id = _doc(conn, outside.as_uri())
    r = handle_suggest_items(conn, _job(doc_id), client=_MustNotBeCalled())
    _assert_unreadable(conn, doc_id, r, "archive")
    escape = _doc(conn, str(imports / ".." / outside.parent.name / "x.pdf"), key="b")
    r = handle_suggest_items(conn, _job(escape), client=_MustNotBeCalled())
    _assert_unreadable(conn, escape, r, "archive")


def test_an_empty_shortlist_turns_none_into_cannot_tell(conn, root):
    path = _pdf(root / "empty.pdf", ["Nothing our catalogue names"])
    doc_id = _doc(conn, path.as_uri())
    stub = _Stub(_answer(outcome="none", covers="dental chairs"))
    r = handle_suggest_items(conn, _job(doc_id), client=stub)
    assert len(stub.calls) == 1                       # the model is still asked
    row = latest_suggestion(conn, doc_id)
    assert row["shortlist_size"] == 0 and row["outcome"] == "cannot-tell"
    assert row["covers"] == "dental chairs"
    assert r["counts"]["none_without_shortlist"] == 1


def test_a_none_that_lists_a_confirmed_item_is_stored_cannot_tell(conn, chirana):
    stub = _Stub(_answer(outcome="none", items=[
        {"item_ref": "CH20112", "basis": "printed-number", "quote": "REF CH20112"}]))
    r = handle_suggest_items(conn, _job(chirana), client=stub)
    row = latest_suggestion(conn, chirana)
    assert row["outcome"] == "cannot-tell"
    assert [i["item_ref"] for i in row["items"]] == ["CH20112"]
    assert r["counts"]["none_with_items"] == 1
    assert "none_with_items" not in row["dropped"]


def test_a_cut_shortlist_keeps_its_none(conn, chirana, monkeypatch):
    monkeypatch.setenv("SUGGEST_MAX_SHORTLIST", "1")
    r = handle_suggest_items(conn, _job(chirana), client=_Stub(_answer(outcome="none")))
    assert r["counts"]["shortlist_cut"] == 1
    assert latest_suggestion(conn, chirana)["outcome"] == "none"


def test_a_bare_archive_path_resolves_under_the_root(conn, root):
    path = _pdf(root / "bare.pdf", ["Injection needle"])
    doc_id = _doc(conn, str(path))
    handle_suggest_items(conn, _job(doc_id), client=_Stub(_answer(outcome="cannot-tell")))
    assert latest_suggestion(conn, doc_id)["outcome"] == "cannot-tell"


def test_usage_and_drops_are_on_the_row_and_the_result(conn, chirana):
    stub = _Stub(_answer(items=[
        {"item_ref": "CH20112", "basis": "printed-number", "quote": "REF CH20112"},
        {"item_ref": "99999", "basis": "named", "quote": "Injection needle"},
        {"item_ref": "25215", "basis": "named", "quote": "sterile swab"},
    ]), usage=(1200, 300))
    r = handle_suggest_items(conn, _job(chirana), client=stub)

    row = latest_suggestion(conn, chirana)
    assert row["dropped"] == {"malformed": 0, "duplicate": 0,
                              "not_on_shortlist": 1, "quote_not_found": 1}
    assert [i["item_ref"] for i in row["items"]] == ["CH20112"]
    assert row["usage"]["input_tokens"] == 1200 and row["usage"]["output_tokens"] == 300
    assert row["usage"]["cost_usd"] > 0
    c = r["counts"]
    assert c["dropped_not_on_shortlist"] == 1 and c["dropped_quote_not_found"] == 1
    assert c["dropped_malformed"] == 0 and c["dropped_duplicate"] == 0
    assert c["shortlist"] == 2 and c["shortlist_cut"] == 0
    assert c["input_tokens"] == 1200 and c["output_tokens"] == 300


def test_the_cap_cut_is_counted_on_the_result(conn, chirana, monkeypatch):
    monkeypatch.setenv("SUGGEST_MAX_SHORTLIST", "1")
    r = handle_suggest_items(conn, _job(chirana), client=_Stub(_answer(outcome="none")))
    assert r["counts"]["shortlist"] == 1 and r["counts"]["shortlist_cut"] == 1
    assert latest_suggestion(conn, chirana)["shortlist_size"] == 1


def test_the_model_sees_only_the_first_pages(conn, root):
    _maker(conn, "SANOLABOR", "312")
    _item(conn, "CH20112", "312", "IGLA INJ. 0,9X40 CHIRANA")
    _item(conn, "LATE77", "999", "FOO BAR", mfr_ref="77881")
    path = _pdf(root / "long.pdf",
                [f"page {i + 1} REF CH20112" for i in range(7)] + ["REF 77881", "x", "y"])
    doc_id = _doc(conn, path.as_uri())
    stub = _Stub(_answer(items=[
        {"item_ref": "CH20112", "basis": "printed-number", "quote": "page 1 REF CH20112"},
        {"item_ref": "LATE77", "basis": "printed-number", "quote": "REF 77881"},
    ]))
    r = handle_suggest_items(conn, _job(doc_id), client=stub)

    with _sent_pdf(stub) as sent:
        assert sent.page_count == 6
    # The shortlist and the quote check read the same six pages the model sees, so
    # a number printed only on page 8 neither shortlists its item nor passes.
    assert "LATE77" not in _prompt(stub)
    assert r["counts"]["dropped_not_on_shortlist"] == 1
    assert [i["item_ref"] for i in latest_suggestion(conn, doc_id)["items"]] == ["CH20112"]


def test_a_quote_from_a_page_the_model_never_saw_is_dropped(conn, root):
    _maker(conn, "SANOLABOR", "312")
    _item(conn, "CH20112", "312", "IGLA INJ. 0,9X40 CHIRANA")
    path = _pdf(root / "long.pdf",
                ["REF CH20112"] + ["filler"] * 6 + ["needle 0,9 x 40 only here"])
    doc_id = _doc(conn, path.as_uri())
    _filed_under(conn, doc_id, "SANOLABOR")
    stub = _Stub(_answer(items=[{"item_ref": "CH20112", "basis": "named",
                                 "quote": "needle 0,9 x 40 only here"}]))
    r = handle_suggest_items(conn, _job(doc_id), client=stub)
    assert r["counts"]["dropped_quote_not_found"] == 1
    assert latest_suggestion(conn, doc_id)["outcome"] == "cannot-tell"


def test_the_file_name_is_its_basename_not_the_path(conn, root):
    _maker(conn, "ACTEON", "10094")
    _item(conn, "E14D", "10094", "WOODPECKER KONICA E14D")
    _item(conn, "DX1", "555", "DENTALIA IMPORTS TESTNI ARTIKEL")
    path = _pdf(root / "ACTEON" / "doc" / "abc__woodpecker_tips.pdf", [""])
    doc_id = _doc(conn, path.as_uri(),
                  source_url="/imports/dentalia-web/IMPORTS/DENTALIA/woodpecker_tips.pdf")
    stub = _Stub(_answer(outcome="none"))
    handle_suggest_items(conn, _job(doc_id), client=stub)
    prompt = _prompt(stub)
    assert "E14D | WOODPECKER KONICA E14D | file name: WOODPECKER" in prompt
    assert "DX1" not in prompt


def test_an_uploaded_file_name_drops_the_upload_marker(conn, root):
    _maker(conn, "ACTEON", "10094")
    _item(conn, "E14D", "10094", "WOODPECKER KONICA E14D")
    path = _pdf(root / "up.pdf", [""])
    doc_id = _doc(conn, path.as_uri(), source_url="upload:woodpecker tips.pdf")
    stub = _Stub(_answer(outcome="none"))
    handle_suggest_items(conn, _job(doc_id), client=stub)
    assert "file name: WOODPECKER" in _prompt(stub)


def test_without_a_source_url_the_archive_name_loses_its_hash_prefix(conn, root):
    _maker(conn, "ACTEON", "10094")
    _item(conn, "E14D", "10094", "WOODPECKER KONICA E14D")
    _item(conn, "HX1", "555", "HASH ARTIKEL")
    path = _pdf(root / "ACTEON" / "doc" / "hash-a__woodpecker.pdf", [""])
    doc_id = _doc(conn, path.as_uri())
    stub = _Stub(_answer(outcome="none"))
    handle_suggest_items(conn, _job(doc_id), client=stub)
    assert "file name: WOODPECKER" in _prompt(stub)
    assert "HX1" not in _prompt(stub)


def test_a_scan_keeps_quotes_unchecked(conn, root):
    _maker(conn, "SANOLABOR", "312")
    _item(conn, "CH20112", "312", "IGLA INJ. 0,9X40 CHIRANA")
    path = _pdf(root / "scan.pdf", ["", ""])
    doc_id = _doc(conn, path.as_uri())
    _filed_under(conn, doc_id, "SANOLABOR")
    stub = _Stub(_answer(items=[{"item_ref": "CH20112", "basis": "named",
                                 "quote": "Injection needle 0,9 x 40"}]))
    handle_suggest_items(conn, _job(doc_id), client=stub)
    [item] = latest_suggestion(conn, doc_id)["items"]
    assert item["item_ref"] == "CH20112" and item["checked"] is False


def test_an_answer_that_is_not_the_json_asked_for_is_stored_unreadable(conn, chirana):
    r = handle_suggest_items(conn, _job(chirana), client=_Stub("I think it is needles."))
    row = latest_suggestion(conn, chirana)
    assert row["outcome"] == "unreadable" and row["items"] == []
    assert r["counts"]["suggestions_written"] == 1


def test_latest_suggestion_is_the_newest_row(conn, chirana):
    assert latest_suggestion(conn, chirana) is None
    handle_suggest_items(conn, _job(chirana, job_id=1), client=_Stub(_answer(outcome="none")))
    handle_suggest_items(conn, _job(chirana, job_id=2), client=_Stub(_answer(
        items=[{"item_ref": "CH20112", "basis": "printed-number", "quote": "REF CH20112"}])))
    row = latest_suggestion(conn, chirana)
    assert row["job_id"] == 2 and row["outcome"] == "found"


def test_suggest_items_is_registered():
    import app.workers.runner  # noqa: F401  (the worker's registrations)
    from app.handlers import HANDLERS
    assert HANDLERS["suggest.items"] is handle_suggest_items


def test_the_api_role_may_read_but_not_write_item_suggestion(conn):
    row = conn.execute(
        "SELECT has_table_privilege('dentalia_api','item_suggestion','SELECT') AS r, "
        "       has_table_privilege('dentalia_api','item_suggestion','INSERT') AS w"
    ).fetchone()
    assert row["r"] is True and row["w"] is False
