"""Suggest items on Review: the shortlist, the model request and the answer checks.

A Review document with no manufacturer gets a button; the `suggest.items` job
builds a rule-made shortlist of catalogue items, sends the PDF's first pages
and the shortlist to the model once, and stores the checked answer
(docs/decisions.md, 2026-12-09). This module holds the pure pieces that job calls.

The answer is UI context only (invariant 12, candidate ranking): never
evidence, never a GATE or VALIDATE input, never re-read by another stage.
"""

from __future__ import annotations

import base64
import json
import os
import re
from dataclasses import dataclass

import pymupdf

from app.import_folders import manufacturers_for_folder

#: The model's answer budget. The spike's figure: Haiku 5.5 thinks by default
#: and the thinking counts against it.
MAX_TOKENS = 8000

#: A word shorter than this never pulls items in.
MIN_WORD_LEN = 4

#: A printed number shorter than this (after dropping punctuation) never
#: matches an item: 2 to 4 character numbers are page numbers, years, postal
#: codes and sizes, and would pull in an item at random.
MIN_REF_LEN = 5

#: Words of company names and document boilerplate, from the spike. Rare in
#: item names is not enough for these: "MEDICAL" in a handful of names says
#: nothing about the document.
STOP_WORDS = frozenset("""
GMBH LTD LIMITED INC LLC SPA SRL PVT PRIVATE PRODUCTS MEDICAL DENTAL INSTRUMENT
COMPANY TECHNOLOGY MANUFACTURING RESEARCH INTERNATIONAL CORPORATION DOC
DECLARATION CONFORMITY CERTIFICATE MDR MDD ENG ISSUE DATE CLASS IIA IIB QMS
CONFIRMATION LETTER EXTENSION WITH ANNEX TECH SYSTEMS USER INSTALLATION ENGLISH
STERILE
""".split())

BASES = ("printed-number", "named", "described")
OUTCOMES = ("found", "none", "cannot-tell")

# Words split on anything that is not a letter or digit; the SQL below splits
# item names with the same class (`\W` and `_`), so both sides agree.
_WORD_SPLIT = re.compile(r"[\W_]+")
# Printed numbers keep their dots, dashes and slashes and split on spacing and
# list punctuation, so "REF: 606.20.110," is one token.
_TOKEN_SPLIT = re.compile(r"[\s,;:()\[\]{}<>|\"']+")
_NOT_ALNUM = re.compile(r"[^0-9A-Za-z]")

_ITEM_COLUMNS = (
    "m.item_ref, m.name, COALESCE(a.canonical_name, m.manufacturer_raw) AS manufacturer"
)
_ALIAS_JOIN = "LEFT JOIN manufacturer_alias a ON a.raw_name = m.manufacturer_raw"


@dataclass(frozen=True)
class Candidate:
    item_ref: str
    name: str
    manufacturer: str
    why: str


@dataclass(frozen=True)
class Pick:
    item_ref: str
    manufacturer: str
    basis: str
    quote: str
    checked: bool


@dataclass(frozen=True)
class Answer:
    outcome: str
    covers: str
    items: tuple[Pick, ...]


# --------------------------------------------------------------------------- #
# The shortlist
# --------------------------------------------------------------------------- #

def _words(s: str) -> list[str]:
    """Upper-cased words worth searching, in first-seen order."""
    seen: dict[str, None] = {}
    for w in _WORD_SPLIT.split(s.upper()):
        if len(w) >= MIN_WORD_LEN and not w.isdigit() and w not in STOP_WORDS:
            seen.setdefault(w)
    return list(seen)


def _ref_key(s: str) -> str:
    return _NOT_ALNUM.sub("", s).upper()


def _printed_numbers(text: str) -> dict[str, str]:
    """Normalised key -> the token as printed, for tokens that can be a number."""
    found: dict[str, str] = {}
    for token in _TOKEN_SPLIT.split(text):
        key = _ref_key(token)
        if len(key) >= MIN_REF_LEN and any(c.isdigit() for c in key):
            found.setdefault(key, token)
    return found


def _folder_items(conn, folders: list[str]) -> list[Candidate]:
    owner: dict[str, str] = {}   # canonical manufacturer -> first folder naming it
    for folder in sorted(folders):
        names, _basis = manufacturers_for_folder(conn, folder)
        for name in names:
            owner.setdefault(name, folder)
    if not owner:
        return []
    rows = conn.execute(
        f"SELECT {_ITEM_COLUMNS} FROM item_mirror m {_ALIAS_JOIN} "
        "WHERE COALESCE(a.canonical_name, m.manufacturer_raw) = ANY(%s) "
        "ORDER BY m.item_ref",
        (list(owner),),
    ).fetchall()
    return [Candidate(r["item_ref"], r["name"], r["manufacturer"],
                      f"filed under {owner[r['manufacturer']]}")
            for r in rows]


def _rare_word_items(conn, words: list[str], rare_max: int) -> dict[str, list[dict]]:
    """word -> the items whose name carries it, for words in at most
    `rare_max` item names. Whole words, case-insensitive."""
    if not words:
        return {}
    rows = conn.execute(
        r"""
        WITH hits AS (
            SELECT DISTINCT m.item_ref, upper(w) AS word
              FROM item_mirror m,
                   regexp_split_to_table(m.name, '[\W_]+') AS w
             WHERE upper(w) = ANY(%(words)s)
        ), rare AS (
            SELECT word FROM hits GROUP BY word HAVING count(*) <= %(rare_max)s
        )
        SELECT h.word, """ + _ITEM_COLUMNS + """
          FROM hits h
          JOIN rare USING (word)
          JOIN item_mirror m ON m.item_ref = h.item_ref
          """ + _ALIAS_JOIN + """
         ORDER BY m.item_ref
        """,
        {"words": words, "rare_max": rare_max},
    ).fetchall()
    out: dict[str, list[dict]] = {}
    for r in rows:
        out.setdefault(r["word"], []).append(r)
    return out


def _from_words(hits: dict[str, list[dict]], words: list[tuple[str, str]]) -> list[Candidate]:
    """Candidates for (word, why-prefix) pairs, first reason wins, by item_ref."""
    picked: dict[str, Candidate] = {}
    for word, label in words:
        for r in hits.get(word, ()):
            picked.setdefault(r["item_ref"], Candidate(
                r["item_ref"], r["name"], r["manufacturer"], f"{label}: {word}"))
    return [picked[k] for k in sorted(picked)]


def _number_items(conn, text: str) -> list[Candidate]:
    printed = _printed_numbers(text)
    if not printed:
        return []
    rows = conn.execute(
        f"""
        SELECT {_ITEM_COLUMNS},
               upper(regexp_replace(m.item_ref, '[^0-9A-Za-z]', '', 'g')) AS k_item,
               upper(regexp_replace(coalesce(m.mfr_ref, ''), '[^0-9A-Za-z]', '', 'g')) AS k_mfr
          FROM item_mirror m {_ALIAS_JOIN}
         WHERE upper(regexp_replace(m.item_ref, '[^0-9A-Za-z]', '', 'g')) = ANY(%(keys)s)
            OR upper(regexp_replace(coalesce(m.mfr_ref, ''), '[^0-9A-Za-z]', '', 'g')) = ANY(%(keys)s)
         ORDER BY m.item_ref
        """,
        {"keys": list(printed)},
    ).fetchall()
    return [Candidate(r["item_ref"], r["name"], r["manufacturer"],
                      f"number printed: {printed.get(r['k_item']) or printed[r['k_mfr']]}")
            for r in rows]


def shortlist(conn, *, folders: list[str], printed_maker: str, file_name: str, text: str,
              cap: int, rare_max: int) -> tuple[list[Candidate], int]:
    """The catalogue items the model may choose from, and how many the cap cut.

    In this order, each source by item_ref, an item listed once under its first
    reason: items whose item_ref or mfr_ref the text layer prints; every item
    of the manufacturers the import folders map to, those whose name also
    carries a rare word below first; items whose name carries a rare word of
    the printed manufacturer or the file name; items whose name carries a rare
    word of the text layer. Printed numbers lead so a large folder cannot push
    the most precise match past the cap. A rare word has at least
    `MIN_WORD_LEN` characters, is not all digits, is not a `STOP_WORDS` entry
    and is in at most `rare_max` item names. The order is fixed so the cap cuts
    the same rows every time.
    """
    maker_words = _words(printed_maker)
    file_words = _words(os.path.splitext(file_name)[0])
    text_words = _words(text)
    hits = _rare_word_items(conn, list(dict.fromkeys(maker_words + file_words + text_words)),
                            rare_max)

    # Inside the folder source, items that also carry a word of the document
    # lead: a folder larger than the cap would otherwise cut every word signal.
    worded = {r["item_ref"] for rows in hits.values() for r in rows}
    folder = _folder_items(conn, folders)
    folder = ([c for c in folder if c.item_ref in worded]
              + [c for c in folder if c.item_ref not in worded])

    sources = [
        _number_items(conn, text),
        folder,
        _from_words(hits, [(w, "maker name") for w in maker_words]
                    + [(w, "file name") for w in file_words]),
        _from_words(hits, [(w, "document word") for w in text_words]),
    ]
    out: dict[str, Candidate] = {}
    for source in sources:
        for c in source:
            out.setdefault(c.item_ref, c)
    cands = list(out.values())
    return cands[:cap], max(0, len(cands) - cap)


# --------------------------------------------------------------------------- #
# The request
# --------------------------------------------------------------------------- #

def first_pages(pdf: bytes, n: int) -> bytes:
    """The PDF's first `n` pages (at least one); the bytes unchanged when it
    has no more."""
    n = max(1, n)
    with pymupdf.open(stream=pdf, filetype="pdf") as src:
        if src.page_count <= n:
            return pdf
        with pymupdf.open() as out:
            out.insert_pdf(src, from_page=0, to_page=n - 1)
            return out.tobytes()


PROMPT = """You help Dentalia, a Slovenian dental distributor, link compliance documents to the catalogue items they cover.

{maker_line} {supplier_line}
Item names are in Slovenian and abbreviated (IGLA = needle, BRIZGA = syringe, KOMPRESA = swab, KONICA = tip, KOS = pieces).

Candidate catalogue items (item number | name | why it is a candidate):
{rows}

Which of these items is a product this document covers? Pick an item only if the document names or clearly describes that product (model name, product type and size, article number). Do not pick items just because they come from the same supplier.
If none fit, say so and say what the document covers instead.
Use outcome "cannot-tell" when the document names a product group but no products, so no item can be chosen from it.

Answer with JSON only:
{{"covers": "<one line: what products the document covers>",
  "outcome": "found | none | cannot-tell",
  "items": [{{"item_ref": "...", "basis": "printed-number | named | described", "quote": "<verbatim words from the document>"}}]}}"""


def _prompt(candidates: list[Candidate], printed_maker: str, suppliers: list[str]) -> str:
    maker_line = (f'The attached document names "{printed_maker}" as its manufacturer.'
                  if printed_maker.strip() else
                  "We could not read a manufacturer name from the attached document.")
    if not suppliers:
        supplier_line = "Dentalia did not file it under a supplier."
    else:
        quoted = ", ".join(f'"{s}"' for s in suppliers)
        noun = "supplier" if len(suppliers) == 1 else "suppliers"
        supplier_line = f"Dentalia filed it under its {noun} {quoted}."
    rows = "\n".join(f"{c.item_ref} | {c.name} | {c.why}" for c in candidates) or "(none)"
    return PROMPT.format(maker_line=maker_line, supplier_line=supplier_line, rows=rows)


def request_params(model: str, pdf: bytes, candidates: list[Candidate], printed_maker: str,
                   suppliers: list[str]) -> dict:
    """The `client.messages.create(**params)` body: the PDF as a document block,
    then the prompt with the shortlist as rows. Pass `first_pages` output."""
    return {
        "model": model,
        "max_tokens": MAX_TOKENS,
        "messages": [{"role": "user", "content": [
            {"type": "document", "source": {
                "type": "base64", "media_type": "application/pdf",
                "data": base64.b64encode(pdf).decode("ascii")}},
            {"type": "text", "text": _prompt(candidates, printed_maker, suppliers)},
        ]}],
    }


# --------------------------------------------------------------------------- #
# The answer
# --------------------------------------------------------------------------- #

_UNREADABLE = Answer("unreadable", "", ())
_JSON_OBJECT = re.compile(r"\{.*\}", re.S)


def parse_answer(message) -> Answer:
    """The model's JSON, from its text blocks only (Haiku 5.5 sends thinking
    blocks first). Anything that is not the JSON asked for is `unreadable`.

    Items are taken as given, a malformed one (no string item_ref, a basis
    outside `BASES`, not an object) as a Pick with an empty item_ref or the
    odd basis: `check_answer` drops and counts those, so a drop is never
    silent."""
    text = "".join(getattr(b, "text", "") or "" for b in getattr(message, "content", ())
                   if getattr(b, "type", None) == "text")
    m = _JSON_OBJECT.search(text)
    if not m:
        return _UNREADABLE
    try:
        data = json.loads(m.group(0))
    except json.JSONDecodeError:
        return _UNREADABLE
    if not isinstance(data, dict) or data.get("outcome") not in OUTCOMES:
        return _UNREADABLE
    raw_items = data.get("items", [])
    if not isinstance(raw_items, list):
        return _UNREADABLE
    covers = data.get("covers")
    picks = []
    for it in raw_items:
        it = it if isinstance(it, dict) else {}
        ref, basis, quote = it.get("item_ref"), it.get("basis"), it.get("quote")
        picks.append(Pick(
            item_ref=ref.strip() if isinstance(ref, str) else "",
            manufacturer="",
            basis=basis if isinstance(basis, str) else "",
            quote=quote if isinstance(quote, str) else "",
            checked=False,
        ))
    return Answer(data["outcome"], covers if isinstance(covers, str) else "", tuple(picks))


def _fold(s: str) -> str:
    return " ".join(s.split()).casefold()


def check_answer(answer: Answer, candidates: list[Candidate],
                 text: str) -> tuple[Answer, dict[str, int]]:
    """Keep only what can be shown: items on the shortlist, once each, whose
    quote is on the text layer (whitespace and case folded). On a scan (empty
    text layer) quotes cannot be checked and are kept with `checked=False`.
    A "found" answer left with no items becomes "cannot-tell" when any drop was
    a quote not found, otherwise "none". A "none" that still has kept items
    becomes "cannot-tell", items kept: an item the document names is not
    "nothing in our catalogue", and "none" offers Reject. Returns the kept
    answer and the drop counts."""
    by_ref = {c.item_ref: c for c in candidates}
    scan = not text.strip()
    page = "" if scan else _fold(text)
    counts = {"malformed": 0, "duplicate": 0, "not_on_shortlist": 0, "quote_not_found": 0}
    kept: list[Pick] = []
    seen: set[str] = set()
    for p in answer.items:
        if not p.item_ref or p.basis not in BASES:
            counts["malformed"] += 1
        elif p.item_ref in seen:
            counts["duplicate"] += 1
        elif p.item_ref not in by_ref:
            counts["not_on_shortlist"] += 1
        elif not scan and (not p.quote.strip() or _fold(p.quote) not in page):
            counts["quote_not_found"] += 1
        else:
            seen.add(p.item_ref)
            kept.append(Pick(p.item_ref, by_ref[p.item_ref].manufacturer, p.basis, p.quote,
                             checked=not scan))
    outcome = answer.outcome
    if outcome == "found" and not kept:
        # A quote the page does not carry means the model saw something we
        # cannot confirm, not that the catalogue lacks the product.
        outcome = "cannot-tell" if counts["quote_not_found"] else "none"
    elif outcome == "none" and kept:
        outcome = "cannot-tell"
    return Answer(outcome, answer.covers, tuple(kept)), counts
