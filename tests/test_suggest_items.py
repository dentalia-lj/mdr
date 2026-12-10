"""Suggest items: the rule-made shortlist, the model request and the answer checks.

Pure pieces the `suggest.items` job calls (docs/decisions.md, 2026-12-09). The model is
never called here: answers are canned message objects.
"""

from __future__ import annotations

import base64
from types import SimpleNamespace

import pymupdf
import pytest

from app.config import Models, Suggest, load_config
from app.suggest_items import (
    Answer,
    Candidate,
    Pick,
    check_answer,
    first_pages,
    parse_answer,
    request_params,
    shortlist,
)


# --------------------------------------------------------------------------- #
# Seeding
# --------------------------------------------------------------------------- #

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


def _refs(cands):
    return [c.item_ref for c in cands]


def _sl(conn, **kw):
    args = dict(folders=[], printed_maker="", file_name="f.pdf", text="",
                cap=600, rare_max=40)
    args.update(kw)
    return shortlist(conn, **args)


# --------------------------------------------------------------------------- #
# shortlist
# --------------------------------------------------------------------------- #

def test_shortlist_takes_every_item_of_the_folders_manufacturers(conn):
    _maker(conn, "SANOLABOR", "312")
    _item(conn, "CH20112", "312", "IGLA INJ. 0,9X40 CHIRANA")
    _item(conn, "25215", "312", "KOMPRESA NETKANA")
    cands, cut = shortlist(conn, folders=["SANOLABOR"], printed_maker="X", file_name="f.pdf",
                           text="", cap=600, rare_max=40)
    assert {c.item_ref for c in cands} >= {"CH20112", "25215"} and cut == 0
    assert {c.manufacturer for c in cands} == {"SANOLABOR"}
    assert all("SANOLABOR" in c.why for c in cands)


def test_shortlist_adds_items_named_after_the_maker_anywhere(conn):
    _maker(conn, "ACTEON", "10094")
    _item(conn, "E14D", "10094", "WOODPECKER KONICA E14D")
    cands, _ = shortlist(conn, folders=[], printed_maker="Guilin Woodpecker Medical Instrument Co., Ltd",
                         file_name="533209.pdf", text="", cap=600, rare_max=40)
    assert "E14D" in {c.item_ref for c in cands}
    [c] = [c for c in cands if c.item_ref == "E14D"]
    assert c.manufacturer == "ACTEON"
    assert "WOODPECKER" in c.why


def test_shortlist_adds_items_named_after_a_file_name_word(conn):
    _maker(conn, "VOCO", "041")
    _item(conn, "1617X", "041", "VISCALOR DISPENSER")
    cands, _ = _sl(conn, file_name="VOCO_DoC_MDR_VisCalor Dispenser.pdf")
    assert "1617X" in _refs(cands)


def test_shortlist_adds_items_whose_number_the_document_prints(conn):
    _maker(conn, "KOMET", "005")
    _item(conn, "60620110", "005", "SVEDER DIAMANTNI")
    cands, _ = _sl(conn, text="Article list\nREF 606.20.110 diamond bur\n")
    refs = _refs(cands)
    assert "60620110" in refs
    [c] = cands
    assert "606.20.110" in c.why


def test_shortlist_matches_the_suppliers_number_too(conn):
    _maker(conn, "KOMET", "005")
    _item(conn, "K-1", "005", "SVEDER", mfr_ref="H1SEM.204.012")
    cands, _ = _sl(conn, text="REF: H1SEM-204-012, sterile")
    assert _refs(cands) == ["K-1"]


@pytest.mark.parametrize("text", [
    "Ljubljana 1000, page 1234",      # a 4-digit number is too short to be a match
    "Lot 606201100",                  # a longer token containing the number is not it
    "item60620110x",                  # glued to letters: a different token
])
def test_a_number_that_is_not_a_whole_long_token_does_not_match(conn, text):
    _maker(conn, "KOMET", "005")
    _item(conn, "1234", "005", "SVEDER A")
    _item(conn, "60620110", "005", "SVEDER B")
    cands, _ = _sl(conn, text=text)
    assert cands == []


def test_shortlist_adds_items_named_after_a_rare_word_of_the_text_layer(conn):
    _maker(conn, "SABANA", "10135")
    _item(conn, "N100", "10135", "SUKANEC NYLON 3/0")
    cands, _ = _sl(conn, text="Declaration of conformity for Nylon sutures")
    assert "N100" in _refs(cands)


def test_a_common_word_does_not_pull_items_in(conn):
    _maker(conn, "MIX", "900")
    for i in range(41):
        _item(conn, f"D{i:03d}", "900", f"PASTA DENT {i}")
    cands, _ = _sl(conn, printed_maker="dent a pharm", text="DENT DENT")
    refs = set(_refs(cands))
    assert not refs & {f"D{i:03d}" for i in range(41)}


def test_a_word_in_exactly_rare_max_items_still_counts(conn):
    _maker(conn, "MIX", "900")
    for i in range(3):
        _item(conn, f"R{i}", "900", f"KONICA ZORBA {i}")
    cands, _ = _sl(conn, printed_maker="Zorba GmbH", rare_max=3)
    assert _refs(cands) == ["R0", "R1", "R2"]


@pytest.mark.parametrize("maker", ["Abc Co", "Medical Ltd", "1234567 GmbH"])
def test_short_numeric_and_generic_words_are_not_searched(conn, maker):
    _maker(conn, "MIX", "900")
    _item(conn, "X1", "900", "ABC KONICA")
    _item(conn, "X2", "900", "MEDICAL KONICA")
    _item(conn, "X3", "900", "1234567 KONICA")
    cands, _ = _sl(conn, printed_maker=maker)
    assert cands == []


def test_words_match_case_insensitively(conn):
    _maker(conn, "MIX", "900")
    _item(conn, "W1", "900", "Woodpecker konica")
    cands, _ = _sl(conn, printed_maker="WOODPECKER")
    assert _refs(cands) == ["W1"]


def test_printed_numbers_come_first_then_folder_items_then_rare_words(conn):
    _maker(conn, "SANOLABOR", "312")
    _maker(conn, "OTHER", "400")
    _item(conn, "B2", "312", "KOMPRESA")
    _item(conn, "A1", "312", "IGLA")
    _item(conn, "Z9", "400", "ZORBA KONICA")       # maker word
    _item(conn, "Y8", "400", "WAXOR KONICA")       # file-name word
    _item(conn, "C30001", "400", "SVEDER")         # printed number
    _item(conn, "M5", "400", "NYLONIX SUKANEC")    # text word
    _item(conn, "D4", "400", "NYLONIX VLAKNO")     # text word
    cands, cut = _sl(conn, folders=["SANOLABOR"], printed_maker="Zorba",
                     file_name="Waxor DoC.pdf", text="REF C30001 Nylonix sutures")
    assert cut == 0
    assert _refs(cands) == ["C30001", "A1", "B2", "Y8", "Z9", "D4", "M5"]


def test_a_cap_below_the_folder_items_keeps_the_printed_number(conn):
    _maker(conn, "SANOLABOR", "312")
    _maker(conn, "OTHER", "400")
    for ref in ("A1", "A2", "A3", "A4", "A5"):
        _item(conn, ref, "312", f"IGLA {ref}")
    _item(conn, "Z60620110", "400", "SVEDER")
    cands, cut = _sl(conn, folders=["SANOLABOR"], text="REF Z606.20.110", cap=3)
    assert _refs(cands) == ["Z60620110", "A1", "A2"] and cut == 3


@pytest.mark.parametrize("where", [
    {"printed_maker": "Chirana"},
    {"file_name": "Chirana DoC.pdf"},
    {"text": "Chirana needles"},
])
def test_a_folder_item_with_a_word_of_the_document_survives_the_cap_first(conn, where):
    """A folder larger than the cap must not cut every word signal: inside the
    folder source, items that also carry a rare word of the maker, the file
    name or the text come first, then the rest of the folder by item_ref."""
    _maker(conn, "SANOLABOR", "312")
    for ref in ("A1", "A2", "A3", "A4"):
        _item(conn, ref, "312", f"IGLA {ref}")
    _item(conn, "Z9", "312", "CHIRANA KONICA")
    cands, cut = _sl(conn, folders=["SANOLABOR"], cap=2, **where)
    assert _refs(cands) == ["Z9", "A1"] and cut == 3
    assert cands[0].why == "filed under SANOLABOR"


def test_an_item_found_twice_is_listed_once_with_its_first_reason(conn):
    _maker(conn, "SANOLABOR", "312")
    _item(conn, "CH20112", "312", "IGLA CHIRANA")
    cands, _ = _sl(conn, folders=["SANOLABOR"], printed_maker="Chirana",
                   text="REF CH20112")
    assert _refs(cands) == ["CH20112"]
    assert cands[0].why == "number printed: CH20112"


def test_an_unknown_folder_adds_nothing(conn):
    _maker(conn, "SANOLABOR", "312")
    _item(conn, "A1", "312", "IGLA")
    cands, cut = _sl(conn, folders=["PANTHER-SUN"])
    assert cands == [] and cut == 0


def test_the_cap_cuts_and_counts(conn):
    _maker(conn, "SANOLABOR", "312")
    for ref in ("A1", "A2", "A3", "A4", "A5"):
        _item(conn, ref, "312", f"IGLA {ref}")
    cands, cut = _sl(conn, folders=["SANOLABOR"], cap=3)
    assert len(cands) == 3 and cut == 2
    assert _refs(cands) == ["A1", "A2", "A3"]


def test_an_item_without_an_alias_carries_its_raw_manufacturer(conn):
    _item(conn, "W1", "777", "WOODPECKER KONICA")
    cands, _ = _sl(conn, printed_maker="Woodpecker")
    assert cands[0].manufacturer == "777"


# --------------------------------------------------------------------------- #
# first_pages
# --------------------------------------------------------------------------- #

def _pdf(pages: int) -> bytes:
    doc = pymupdf.open()
    for i in range(pages):
        doc.new_page().insert_text((72, 72), f"page {i + 1}")
    return doc.tobytes()


def test_first_pages_keeps_only_n_pages():
    out = first_pages(_pdf(pages=10), 6)
    doc = pymupdf.open(stream=out)
    assert doc.page_count == 6
    assert "page 1" in doc[0].get_text() and "page 6" in doc[5].get_text()


@pytest.mark.parametrize("n", [0, -2])
def test_first_pages_below_one_keeps_the_first_page(n):
    doc = pymupdf.open(stream=first_pages(_pdf(pages=3), n))
    assert doc.page_count == 1 and "page 1" in doc[0].get_text()


@pytest.mark.parametrize("pages", [3, 6])
def test_first_pages_returns_a_short_pdf_unchanged(pages):
    pdf = _pdf(pages=pages)
    assert first_pages(pdf, 6) == pdf


# --------------------------------------------------------------------------- #
# request_params
# --------------------------------------------------------------------------- #

def test_request_params_carries_the_pdf_and_the_rows():
    pdf = _pdf(2)
    cands = [Candidate("CH20112", "IGLA INJ. 0,9X40 CHIRANA", "SANOLABOR", "filed under SANOLABOR"),
             Candidate("25215", "KOMPRESA NETKANA", "SANOLABOR", "filed under SANOLABOR")]
    p = request_params("claude-haiku-5-5", pdf, cands, "CHIRANA T. Injecta, a.s.", ["SANOLABOR"])
    assert p["model"] == "claude-haiku-5-5"
    assert p["max_tokens"] == 8000
    assert "thinking" not in p
    [msg] = p["messages"]
    assert msg["role"] == "user"
    doc_block, text_block = msg["content"]
    assert doc_block["type"] == "document"
    assert doc_block["source"]["media_type"] == "application/pdf"
    assert base64.b64decode(doc_block["source"]["data"]) == pdf
    text = text_block["text"]
    assert text_block["type"] == "text"
    assert "CH20112 | IGLA INJ. 0,9X40 CHIRANA | filed under SANOLABOR" in text
    assert "25215 | KOMPRESA NETKANA | filed under SANOLABOR" in text
    assert '"CHIRANA T. Injecta, a.s."' in text
    assert '"SANOLABOR"' in text
    assert '"outcome"' in text and "cannot-tell" in text
    assert "printed-number | named | described" in text


def test_request_params_says_so_when_there_is_no_maker_or_folder():
    p = request_params("m", _pdf(1), [], "", [])
    text = p["messages"][0]["content"][1]["text"]
    assert '""' not in text
    assert "{" in text  # the JSON template survives formatting


def test_request_params_names_every_folder():
    p = request_params("m", _pdf(1), [], "X", ["KERR", "DENSTPLY"])
    text = p["messages"][0]["content"][1]["text"]
    assert '"KERR"' in text and '"DENSTPLY"' in text


# --------------------------------------------------------------------------- #
# parse_answer
# --------------------------------------------------------------------------- #

def _message(*, thinking=None, text=""):
    blocks = []
    if thinking is not None:
        blocks.append(SimpleNamespace(type="thinking", thinking=thinking))
    blocks.append(SimpleNamespace(type="text", text=text))
    return SimpleNamespace(content=blocks)


@pytest.mark.parametrize("text,outcome", [
    ('{"covers":"c","outcome":"found","items":[{"item_ref":"A","basis":"named","quote":"q"}]}', "found"),
    ('{"covers":"c","outcome":"none","items":[]}', "none"),
    ('{"covers":"c","outcome":"cannot-tell","items":[]}', "cannot-tell"),
    ('I think it covers needles', "unreadable"),
    ('{"covers":"c", "items": [', "unreadable"),
    ('{"covers":"c","outcome":"maybe","items":[]}', "unreadable"),
    ('{"covers":"c","items":[]}', "unreadable"),
    ('["found"]', "unreadable"),
    ('{"covers":"c","outcome":"found","items":"A"}', "unreadable"),
    ('', "unreadable"),
    ('```json\n{"covers":"c","outcome":"none","items":[]}\n```', "none"),
    ('Here is the answer:\n{"covers":"c","outcome":"none","items":[]}\nDone.', "none"),
])
def test_parse_answer(text, outcome):
    assert parse_answer(_message(thinking="...", text=text)).outcome == outcome


def test_parse_answer_reads_the_items():
    a = parse_answer(_message(text='{"covers":"needles","outcome":"found","items":['
                                   '{"item_ref":"A","basis":"named","quote":"q1"},'
                                   '{"item_ref":"B","basis":"printed-number","quote":"q2"}]}'))
    assert a.covers == "needles"
    assert a.items == (Pick("A", "", "named", "q1", False),
                       Pick("B", "", "printed-number", "q2", False))


def test_parse_answer_ignores_json_in_a_thinking_block():
    msg = _message(thinking='{"covers":"x","outcome":"found","items":[]}', text="no json here")
    assert parse_answer(msg).outcome == "unreadable"


def test_unreadable_carries_nothing():
    a = parse_answer(_message(text="prose"))
    assert a == Answer("unreadable", "", ())


def test_parse_answer_never_crashes_on_odd_items():
    a = parse_answer(_message(text='{"covers":"c","outcome":"found","items":['
                                   '"A", {"basis":"named"}, {"item_ref":7,"basis":"named"},'
                                   '{"item_ref":"B","basis":"guess","quote":"q"}]}'))
    assert a.outcome == "found"


# --------------------------------------------------------------------------- #
# check_answer
# --------------------------------------------------------------------------- #

def _cand(ref, manufacturer="SANOLABOR"):
    return Candidate(ref, f"name {ref}", manufacturer, "why")


def _answer(refs, *, quote="q", basis="named", outcome="found"):
    return Answer(outcome, "covers", tuple(Pick(r, "", basis, quote, False) for r in refs))


def test_check_drops_an_item_not_on_the_shortlist():
    a, counts = check_answer(_answer(["A", "Z"]), [_cand("A")], text="")
    assert [p.item_ref for p in a.items] == ["A"] and counts["not_on_shortlist"] == 1


def test_check_drops_a_quote_missing_from_the_text_layer():
    a, counts = check_answer(_answer(["A"], quote="0.9x40mm CH20112"), [_cand("A")], text="other words")
    assert a.items == () and counts["quote_not_found"] == 1


def test_a_quote_matches_across_case_and_line_breaks():
    a, counts = check_answer(_answer(["A"], quote="Sterile  needle 0,9X40"), [_cand("A")],
                             text="Type: sterile\nNEEDLE   0,9x40 mm")
    assert [p.item_ref for p in a.items] == ["A"]
    assert a.items[0].checked is True
    assert counts["quote_not_found"] == 0


def test_an_empty_quote_on_a_text_document_is_not_found():
    a, counts = check_answer(_answer(["A"], quote=""), [_cand("A")], text="words")
    assert a.items == () and counts["quote_not_found"] == 1


def test_on_a_scan_quotes_are_kept_unchecked():
    a, _ = check_answer(_answer(["A"], quote="q"), [_cand("A")], text="")
    assert a.items[0].checked is False


def test_a_whitespace_only_text_layer_is_a_scan():
    a, counts = check_answer(_answer(["A"], quote="q"), [_cand("A")], text=" \n\f ")
    assert a.items[0].checked is False and counts["quote_not_found"] == 0


def test_found_with_every_item_off_the_shortlist_becomes_none():
    a, _ = check_answer(_answer(["Z"]), [_cand("A")], text="")
    assert a.outcome == "none"


def test_found_with_every_item_malformed_or_repeated_becomes_none():
    raw = Answer("found", "c", (Pick("", "", "named", "q", False),
                                Pick("A", "", "guess", "q", False)))
    a, _ = check_answer(raw, [_cand("A")], text="")
    assert a.outcome == "none"


@pytest.mark.parametrize("refs", [["A"], ["A", "Z"]])
def test_found_with_a_quote_not_found_among_the_drops_becomes_cannot_tell(refs):
    a, counts = check_answer(_answer(refs, quote="not on the page"), [_cand("A")],
                             text="other words")
    assert a.items == () and counts["quote_not_found"] == 1
    assert a.outcome == "cannot-tell"


def test_found_with_no_items_becomes_none():
    a, _ = check_answer(_answer([]), [_cand("A")], text="")
    assert a.outcome == "none"


def test_check_takes_the_manufacturer_from_the_shortlist():
    a, _ = check_answer(_answer(["A"]), [_cand("A", "KERRHAWE")], text="")
    assert a.items[0].manufacturer == "KERRHAWE"


def test_check_drops_and_counts_malformed_and_repeated_items():
    raw = parse_answer(_message(text='{"covers":"c","outcome":"found","items":['
                                     '"A", {"basis":"named","quote":"q"},'
                                     '{"item_ref":"B","basis":"guess","quote":"q"},'
                                     '{"item_ref":"A","basis":"named","quote":"q"},'
                                     '{"item_ref":"A","basis":"described","quote":"q"}]}'))
    a, counts = check_answer(raw, [_cand("A"), _cand("B")], text="")
    assert [p.item_ref for p in a.items] == ["A"]
    assert counts == {"malformed": 3, "duplicate": 1, "not_on_shortlist": 0,
                      "quote_not_found": 0}


def test_none_that_still_lists_a_kept_item_becomes_cannot_tell():
    """A confirmed quote is not "nothing in our catalogue": the box must not
    offer Reject beside an item the document names."""
    a, counts = check_answer(_answer(["A"], outcome="none"), [_cand("A")], text="")
    assert a.outcome == "cannot-tell"
    assert [p.item_ref for p in a.items] == ["A"]


def test_none_whose_items_are_all_dropped_stays_none():
    a, counts = check_answer(_answer(["Z"], outcome="none"), [_cand("A")], text="")
    assert a.outcome == "none" and a.items == () and counts["not_on_shortlist"] == 1


def test_cannot_tell_keeps_its_items():
    a, _ = check_answer(_answer(["A"], outcome="cannot-tell"), [_cand("A")], text="")
    assert a.outcome == "cannot-tell" and [p.item_ref for p in a.items] == ["A"]


def test_check_keeps_none_and_cannot_tell_as_they_are():
    for outcome in ("none", "cannot-tell", "unreadable"):
        a, _ = check_answer(_answer([], outcome=outcome), [_cand("A")], text="t")
        assert a.outcome == outcome


# --------------------------------------------------------------------------- #
# Config
# --------------------------------------------------------------------------- #

#: (section, field, env var, default, override)
KEYS = [
    ("models", "suggest", "MODELS_SUGGEST", "claude-haiku-5-5", "claude-sonnet-5-5"),
    ("suggest", "max_pages", "SUGGEST_MAX_PAGES", 6, 3),
    ("suggest", "max_shortlist", "SUGGEST_MAX_SHORTLIST", 600, 200),
    ("suggest", "rare_word_max_items", "SUGGEST_RARE_WORD_MAX_ITEMS", 40, 20),
]


@pytest.mark.parametrize("section, field, env, default, _o", KEYS)
def test_suggest_key_defaults(monkeypatch, section, field, env, default, _o):
    monkeypatch.delenv(env, raising=False)
    monkeypatch.delenv("DENTALIA_CONFIG_TOML", raising=False)
    effective = getattr(getattr(load_config(), section), field)
    cls = {"models": Models, "suggest": Suggest}[section]
    assert effective == default == getattr(cls, field)


@pytest.mark.parametrize("section, field, env, _d, override", KEYS)
def test_suggest_key_reads_env(monkeypatch, section, field, env, _d, override):
    monkeypatch.setenv(env, str(override))
    assert getattr(getattr(load_config(), section), field) == override
