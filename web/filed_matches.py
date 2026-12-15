"""Today's "Filed, but maybe ours" card (2026-11-13).

A filed document has no item link: VALIDATE compared the numbers it prints with
the Business Central numbers of its manufacturer and found none equal
(`no-ref-overlap`). VALIDATE compares exactly, unless the manufacturer's
playbook carries a `ref_normalize` rule (`app/handlers/validate.py`), so a
document printing `606.20.110` for BC's `60620110`, or `0541` for `6050541`,
is filed although it is very likely ours. Measured on the server 2026-11-13:
69 of 1,045 filed documents, 38 after the re-check of the same day.

This looks again, more loosely, and only SUGGESTS: it writes nothing, and the
person adds the item from the document page ("Find items this document
covers..."). Four kinds, strongest first:

* EXACT: the same number once spaces, dots and dashes are dropped and letters
  upper-cased;
* ZEROS: the same number once leading zeros are dropped as well;
* PREFIX: one number is the other with something in front (the printed side
  at least 4 characters, the BC side at least 5 when it is the shorter one).
  Two shapes are left out since 2026-12-15, when 264 matches were read against
  their documents: GC's 10 + six digits (`_RENUMBERED`), and four characters
  that are not a piece of their own in the BC number (`_OWN_PIECE`);
* SUFFIX (2026-12-04): one number is the other with one to three letters added
  at the end, the number itself at least 5 characters and ending in a digit
  (Neodent prints `135.113-ET` for BC's `135.113`). The weakest: the letters
  are a market on one maker's numbers and another product on the next one's,
  which is why VALIDATE folds them only under a playbook's `ref_normalize`.

Each matched item also says whether it is already COVERED: it has a current
document of the same type (`item_document_production`). All of Neodent's 79
were, by a declaration printing the plain numbers, so the suffixed ones may
well be other products.

A manufacturer's items are `manufacturers.item_codes_resolver`, the rule GATE
links with and the picker offers items with. Only the latest reading of the
document's numbers counts. Read-only, on the web's `dentalia_api` connection.

Cost, measured on the server 2026-11-13 (911 filed documents printing 16,152
numbers, 12,391 items of their manufacturers): 130-155 ms per call, most of
it reading the items (48 ms) and indexing them (37 ms). Link checks take 25 ms.
If Today slows, load this card after the page (htmx `load`) before anything
cleverer.
"""
from __future__ import annotations

import json
import re
from collections import defaultdict
from dataclasses import dataclass

from app import manufacturers

EXACT, ZEROS, PREFIX, SUFFIX = "exact", "zeros", "prefix", "suffix"
#: What the card calls each kind: the full name (the key above the table and
#: the legend) and the short one (the label on a row). Order is the card's.
WORDS = {
    EXACT: ("Same number in Business Central", "Same number"),
    PREFIX: ("Number differs by a prefix", "Prefix"),
    SUFFIX: ("Number differs by a suffix", "Suffix"),
    ZEROS: ("Number differs by leading zeros", "Leading zeros"),
}
_ORDER = {EXACT: 0, ZEROS: 1, PREFIX: 2, SUFFIX: 3}
_MIN_PRINTED = 4     # printed side, when it is the shorter one of a prefix pair
_MIN_BC = 5          # BC side, when it is the shorter one
_MIN_STEM = 5        # the number without its suffix, on either side
_SUFFIXED = re.compile(r"(.*[0-9])[A-Z]{1,3}")
#: GC's newer numbers: 10 and six digits, some printed with a zero in front.
#: The six digits are not GC's older 6-digit number: 10003205 is Tooth Mousse,
#: 003205 is Fuji I. All 33 such matches on the server were another product.
_RENUMBERED = re.compile(r"0?10[0-9]{6}")
#: A raw BC number that ends in four characters of their own: nothing between
#: them and no letter attached in front. `UP-1249` and `6050541` do; the ends
#: of `314 6830 014` and `CE0203` do not (Shofu doc 451: 21 of 21 wrong).
_OWN_PIECE = re.compile(r".*(?<![A-Za-z])[0-9A-Za-z]{4}[^0-9A-Za-z]*", re.S)

_FILED = """
SELECT d.doc_id, d.type, d.canonical_manufacturer AS manufacturer,
       d.validity_from IS NULL AS undated, ev.value
  FROM document d
  JOIN LATERAL (SELECT value FROM evidence e
                 WHERE e.doc_id = d.doc_id AND e.field = 'ref_list'
                 ORDER BY e.extract_rev DESC, e.id DESC LIMIT 1) ev ON true
 WHERE d.status = 'filed' AND d.canonical_manufacturer IS NOT NULL
   -- items are added only to a document covering specific items: the picker
   -- is not offered on a whole-range one (document page, `offer_picker`)
   AND d.coverage_scope = 'group'
   AND NOT EXISTS (SELECT 1 FROM item_document l WHERE l.doc_id = d.doc_id)
   AND (%(doc_id)s::bigint IS NULL OR d.doc_id = %(doc_id)s)
"""

# The keys are `_key` in SQL (one pass in Postgres instead of 25k regex calls
# in Python); `test_the_sql_key_is_key` holds the two to the same fold.
_ITEMS = """
SELECT item_ref, mfr_ref, name, manufacturer_raw AS code,
       upper(regexp_replace(item_ref, '[^0-9A-Za-z]', '', 'g')) AS k_item,
       upper(regexp_replace(coalesce(mfr_ref, ''), '[^0-9A-Za-z]', '', 'g')) AS k_mfr
  FROM item_mirror WHERE manufacturer_raw = ANY(%s)
"""


def _key(s: str | None) -> str:
    return re.sub(r"[^0-9A-Za-z]", "", s or "").upper()


def _stem(k: str) -> str | None:
    """A normalised number without the one to three letters at its end, or
    None when it has none or too little is left."""
    m = _SUFFIXED.fullmatch(k)
    return m[1] if m and len(m[1]) >= _MIN_STEM else None


def _tail_counts(n: int, bc: str) -> bool:
    """May a printed number of `n` characters match the end of `bc`, a raw BC
    number? Four characters only where they are a piece of their own."""
    return n > _MIN_PRINTED or (n == _MIN_PRINTED and bool(_OWN_PIECE.fullmatch(bc)))


def _kind(p: str, bc: str | None) -> str | None:
    """A normalised printed number against a raw BC number."""
    b = _key(bc)
    if not p or not b:
        return None
    if p == b:
        return EXACT
    pz, bz = p.lstrip("0"), b.lstrip("0")
    if pz and pz == bz:
        return ZEROS
    if b.endswith(p) and _tail_counts(len(p), bc):
        return PREFIX
    if len(b) >= _MIN_BC and p.endswith(b) and not _RENUMBERED.fullmatch(p):
        return PREFIX
    if _stem(p) == b or _stem(b) == p:
        return SUFFIX
    return None


def classify(printed: str, item_ref: str, mfr_ref: str | None = None) -> str | None:
    """The strongest kind by which `printed` matches an item's own number or
    its manufacturer's number, or None."""
    p = _key(printed)
    kinds = [k for k in (_kind(p, item_ref), _kind(p, mfr_ref)) if k]
    return min(kinds, key=_ORDER.get) if kinds else None


def _split(raw: str, n: int) -> tuple[str, str]:
    """`raw` cut so the second part holds its last `n` letters and digits (and
    whatever separators sit between them): the part that matched."""
    if n <= 0:
        return raw, ""
    seen = 0
    for i in range(len(raw) - 1, -1, -1):
        if raw[i].isascii() and raw[i].isalnum():
            seen += 1
            if seen == n:
                return raw[:i], raw[i:]
    return "", raw


def _split_front(raw: str, n: int) -> tuple[str, str]:
    """`raw` cut so the first part holds its first `n` letters and digits: the
    part that matched, when the difference is a suffix."""
    seen = 0
    for i, c in enumerate(raw):
        if c.isascii() and c.isalnum():
            seen += 1
            if seen == n:
                return raw[:i + 1], raw[i + 1:]
    return raw, ""


@dataclass
class Match:
    """One BC item a printed number matches, and which part of each matched,
    shown in bold on the card: the end of both numbers (equal, equal once
    zeros go, or one ends with the other), or the start of both when the
    difference is a suffix, which is then the `tail`."""
    item_ref: str
    item_name: str | None
    kind: str
    printed: str
    printed_head: str
    printed_match: str
    bc: str                 # the BC number that matched: the item's own, or its maker's
    bc_head: str
    bc_match: str
    via_maker: bool         # matched the manufacturer's number (mfr_ref), not the item's
    printed_tail: str = ""  # what follows the matched part: the suffix
    bc_tail: str = ""
    covered: bool = False   # the item has a current document of the same type


def explain(printed: str, item_ref: str, mfr_ref: str | None,
            name: str | None) -> Match | None:
    p = _key(printed)
    best = None
    for bc, via_maker in ((item_ref, False), (mfr_ref, True)):
        b = _key(bc)
        kind = _kind(p, bc)
        if kind and (best is None or _ORDER[kind] < _ORDER[best[0]]):
            best = (kind, bc, b, via_maker)
    if best is None:
        return None
    kind, bc, b, via_maker = best
    if kind == SUFFIX:
        n = min(len(p), len(b))
        pm, pt = _split_front(printed, n)
        bm, bt = _split_front(bc, n)
        return Match(item_ref=item_ref, item_name=name, kind=kind, printed=printed,
                     printed_head="", printed_match=pm, bc=bc, bc_head="", bc_match=bm,
                     via_maker=via_maker, printed_tail=pt, bc_tail=bt)
    n = (len(p) if kind == EXACT else len(p.lstrip("0")) if kind == ZEROS
         else min(len(p), len(b)))
    ph, pm = _split(printed, n)
    bh, bm = _split(bc, n)
    return Match(item_ref=item_ref, item_name=name, kind=kind, printed=printed,
                 printed_head=ph, printed_match=pm, bc=bc, bc_head=bh, bc_match=bm,
                 via_maker=via_maker)


@dataclass
class Row:
    doc_id: int
    doc_type: str
    manufacturer: str
    kind: str
    printed: str        # as the document prints it
    item_ref: str
    item_name: str | None
    more: int           # other items matched by the same kind
    matches: list[Match]    # every item matched, strongest kind first; [0] is the row's
    undated: bool = False   # no issue date: items cannot be added until one is set

    @property
    def match(self) -> Match:
        return self.matches[0]

    @property
    def covered(self) -> int:
        """How many of the matched items already have a current document of
        this document's type."""
        return sum(m.covered for m in self.matches)


@dataclass
class Found:
    rows: list[Row]
    counts: dict[str, int]

    @property
    def total(self) -> int:
        return len(self.rows)


class _Index:
    """One manufacturer's items, looked up by normalised number, so a document
    costs a few dictionary reads per printed number, not one comparison per
    item. Gives the same answer as `classify` over every item (pinned by
    `test_the_index_agrees_with_classify`)."""

    def __init__(self, items: list[dict], printed: set[str] | None = None):
        """`printed`: the normalised numbers that will be looked up, when known.
        A BC number's tails are then kept only where one of them is printed,
        which halves the build (77 -> 37 ms over the server's 12,391 items,
        2026-11-13); None keeps every tail."""
        self.names: dict[str, str | None] = {}
        self.makers: dict[str, str | None] = {}
        self.exact: dict[str, set[str]] = defaultdict(set)
        self.zeros: dict[str, set[str]] = defaultdict(set)
        self.tails: dict[str, set[str]] = defaultdict(set)
        self.stems: dict[str, set[str]] = defaultdict(set)
        for it in items:
            ref = it["item_ref"]
            self.names[ref] = it["name"]
            self.makers[ref] = it["mfr_ref"]
            for b, bc in ((it["k_item"], ref), (it["k_mfr"], it["mfr_ref"])):
                if not b:
                    continue
                self.exact[b].add(ref)
                bz = b.lstrip("0")
                if bz:
                    self.zeros[bz].add(ref)
                for i in range(1, len(b) - _MIN_PRINTED + 1):
                    tail = b[i:]
                    if ((printed is None or tail in printed)
                            and _tail_counts(len(tail), bc)):
                        self.tails[tail].add(ref)
                stem = _stem(b)
                if stem:
                    self.stems[stem].add(ref)

    def match(self, p: str) -> list[tuple[str, str]]:
        """(item_ref, kind) for every item `p` matches, strongest kind per item."""
        if not p:
            return []
        out: dict[str, str] = {}

        def put(refs, kind):
            for r in refs:
                if r not in out or _ORDER[kind] < _ORDER[out[r]]:
                    out[r] = kind

        put(self.exact.get(p, ()), EXACT)
        if p.lstrip("0"):
            put(self.zeros.get(p.lstrip("0"), ()), ZEROS)
        if len(p) >= _MIN_PRINTED:
            put(self.tails.get(p, ()), PREFIX)
        if not _RENUMBERED.fullmatch(p):
            for i in range(1, len(p) - _MIN_BC + 1):
                put(self.exact.get(p[i:], ()), PREFIX)
        put(self.stems.get(p, ()), SUFFIX)
        stem = _stem(p)
        if stem:
            put(self.exact.get(stem, ()), SUFFIX)
        return list(out.items())


def _refs(value: str) -> list[str]:
    try:
        refs = json.loads(value)
    except (TypeError, ValueError):
        return []
    return [r for r in refs if isinstance(r, str)] if isinstance(refs, list) else []


def _mark_covered(conn, rows: list[Row]) -> None:
    refs = sorted({m.item_ref for r in rows for m in r.matches})
    if not refs:
        return
    held = {(h["item_ref"], h["type"]) for h in conn.execute(
        "SELECT DISTINCT item_ref, type FROM item_document_production "
        "WHERE item_ref = ANY(%s)", (refs,)).fetchall()}
    for r in rows:
        for m in r.matches:
            m.covered = (m.item_ref, r.doc_type) in held


def for_document(conn, doc_id: int) -> Row | None:
    """The one document's row (its page and its picker), or None when it is
    not a filed document with no item whose numbers come close."""
    rows = find(conn, doc_id).rows
    return rows[0] if rows else None


def find(conn, doc_id: int | None = None) -> Found:
    docs = [(r, _refs(r["value"]))
            for r in conn.execute(_FILED, {"doc_id": doc_id}).fetchall()]
    docs = [(r, refs) for r, refs in docs if refs]
    codes_for = manufacturers.item_codes_resolver(conn)
    codes = {m: set(codes_for(m)) for m in {r["manufacturer"] for r, _ in docs}}
    items: dict[str, list[dict]] = defaultdict(list)
    wanted = sorted(set().union(*codes.values())) if codes else []
    for it in conn.execute(_ITEMS, (wanted,)).fetchall() if wanted else []:
        items[it["code"]].append(it)

    printed_by: dict[str, set[str]] = defaultdict(set)
    for d, refs in docs:
        printed_by[d["manufacturer"]].update(_key(r) for r in refs)
    index: dict[str, _Index] = {}
    rows: list[Row] = []
    for d, refs in docs:
        idx = index.get(d["manufacturer"])
        if idx is None:
            idx = index[d["manufacturer"]] = _Index(
                [it for c in codes[d["manufacturer"]] for it in items.get(c, ())],
                printed_by[d["manufacturer"]])
        best_of: dict[str, tuple[int, str]] = {}      # item_ref -> (order, printed)
        for printed in refs:
            for item_ref, kind in idx.match(_key(printed)):
                cand = (_ORDER[kind], printed)
                if item_ref not in best_of or cand < best_of[item_ref]:
                    best_of[item_ref] = cand
        if not best_of:
            continue
        top = min(o for o, _ in best_of.values())
        same = sorted(i for i, (o, _) in best_of.items() if o == top)
        kind = next(k for k, o in _ORDER.items() if o == top)
        matches = [explain(best_of[i][1], i, idx.makers[i], idx.names[i])
                   for i in sorted(best_of, key=lambda i: (best_of[i][0], i))]
        rows.append(Row(doc_id=d["doc_id"], doc_type=d["type"],
                        manufacturer=d["manufacturer"], kind=kind,
                        printed=best_of[same[0]][1], item_ref=same[0],
                        item_name=idx.names[same[0]], more=len(same) - 1,
                        matches=matches, undated=d["undated"]))
    _mark_covered(conn, rows)
    # Listed in the card's order (WORDS: same number, prefix, suffix, leading
    # zeros; the approved mockup plus the suffix), which is not `_ORDER`: that one only decides which
    # kind a document falls under when it matches several ways.
    shown = {k: i for i, k in enumerate(WORDS)}
    rows.sort(key=lambda r: (shown[r.kind], r.manufacturer, r.doc_id))
    counts = {k: sum(1 for r in rows if r.kind == k) for k in WORDS}
    return Found(rows=rows, counts=counts)
