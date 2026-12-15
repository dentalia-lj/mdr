"""Today's Printed, not linked list, with Newer document, not linked on top
(2026-12-14; the spec calls them Missing items and Newer on file).

A published document that covers specific items prints the numbers of the
items it covers. VALIDATE matched them once, when the document was read; an
item that reached Business Central after that, or a non-device item VALIDATE
never compares, stays unlinked. The 2026-12-14 re-check linked 618 such items
on 93 documents (jobs 33518-33610); this keeps the rest in view.

Two sections, both read-only. They only SUGGEST: the person adds the item from
the document page ("Add items this document covers..."), and nothing here
writes or queues anything.

* Printed, not linked (`Found.missing`): a `production` document with a manufacturer, covering
  specific items (`coverage_scope = 'group'`, the documents the picker is
  offered on), whose latest `ref_list` reading matches an item of its
  manufacturer that has no link to the document in ANY status. A rejected or
  retracted link means a person said no, so it is never raised again. Matching
  is `web/filed_matches.py`'s (same number, leading zeros, prefix, suffix), on
  the picker's item set: the manufacturer's codes plus those of every brand
  listing it as a subcontractor, as `web/link_checks.py` reads them.
* Newer document, not linked (`Found.newer`): an exact or leading-zero match whose document would outrank
  every current document of its type for that item (`item_document_production`)
  under the currency rule: MDR first, then the newest issue date. An undated
  document, or an undated current one, never counts as newer, and an issue date
  after today counts as undated (migration 072). These rows leave the first section.

Filed documents are left to Filed, but maybe ours, superseded ones to history,
and whole-range ones to GATE and currency. Spec:
docs/superpowers/specs/2026-12-14-link-recheck-design.md § 5.1.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from typing import NamedTuple

from app import manufacturers, subcontractors
from web import filed_matches
from web.filed_matches import EXACT, WORDS, ZEROS, _ITEMS, _Index, _key, _ORDER, _refs, explain

# `filed_matches._FILED`'s shape, for published documents, with their link
# check left to Python: here an item linked in any status drops, not the document.
_PUBLISHED = """
SELECT d.doc_id, d.type, d.canonical_manufacturer AS manufacturer,
       d.regulation, d.validity_from AS issued, ev.value
  FROM document d
  JOIN LATERAL (SELECT value FROM evidence e
                 WHERE e.doc_id = d.doc_id AND e.field = 'ref_list'
                 ORDER BY e.extract_rev DESC, e.id DESC LIMIT 1) ev ON true
 WHERE d.status = 'production' AND d.canonical_manufacturer IS NOT NULL
   AND d.coverage_scope = 'group'
   AND (%(doc_id)s::bigint IS NULL OR d.doc_id = %(doc_id)s)
"""


class Current(NamedTuple):
    """One of an item's current documents of a type."""
    doc_id: int
    regulation: str | None
    issued: date | None


@dataclass
class Missing:
    """One document and the items it prints but does not link."""
    doc_id: int
    doc_type: str
    manufacturer: str
    matches: list[filed_matches.Match]    # strongest kind first, then item_ref
    #: `filed_matches.Row`'s flag, so both lists render through one table
    #: (`_filed_match.html`). Not asked here: these documents are published.
    undated: bool = False

    @property
    def match(self) -> filed_matches.Match:
        return self.matches[0]

    @property
    def kind(self) -> str:
        return self.matches[0].kind

    @property
    def more(self) -> int:
        """Every other item, of any kind: each one is a link to add."""
        return len(self.matches) - 1

    @property
    def counts(self) -> dict[str, int]:
        """How many matches of each kind, in the card's order, none of zero."""
        n = {k: sum(1 for m in self.matches if m.kind == k) for k in WORDS}
        return {k: c for k, c in n.items() if c}

    @property
    def covered(self) -> int:
        """How many of the items already have a current document of this type."""
        return sum(m.covered for m in self.matches)


@dataclass
class Newer:
    """One item this document would become the current document for."""
    doc_id: int
    doc_type: str
    manufacturer: str
    regulation: str | None
    issued: date
    match: filed_matches.Match
    current: list[Current]                # the item's current documents of doc_type


@dataclass
class Found:
    missing: list[Missing]
    newer: list[Newer]

    @property
    def missing_items(self) -> int:
        return sum(len(m.matches) for m in self.missing)

    @property
    def counts(self) -> dict[str, int]:
        """Missing matches of each kind over every document: the card's key."""
        n = {k: sum(m.counts.get(k, 0) for m in self.missing) for k in WORDS}
        return {k: c for k, c in n.items() if c}

    @property
    def problems(self) -> int:
        return self.missing_items + len(self.newer)

    @property
    def documents(self) -> int:
        """How many documents the items of both parts are printed on."""
        return len({m.doc_id for m in self.missing} | {n.doc_id for n in self.newer})


def outranks(doc: tuple[str | None, date | None],
             current: tuple[str | None, date | None], *, today: date) -> bool:
    """Would a document of (regulation, issue date) `doc` be current over one of
    `current`? Only when both are dated, neither after today."""
    (reg, issued), (cur_reg, cur_issued) = doc, current
    if issued is None or cur_issued is None or issued > today or cur_issued > today:
        return False
    return (reg == "MDR", issued) > (cur_reg == "MDR", cur_issued)


def for_document(conn, doc_id: int) -> Missing | None:
    """Every unlinked match of one published document, both sections
    together, strongest kind first: what its item picker lists first. None
    when it is not such a document or nothing is unlinked."""
    found = find(conn, doc_id=doc_id)
    matches = [m for d in found.missing for m in d.matches] + [n.match for n in found.newer]
    if not matches:
        return None
    first = found.missing[0] if found.missing else found.newer[0]
    matches.sort(key=lambda m: (_ORDER[m.kind], m.item_ref))
    return Missing(doc_id=doc_id, doc_type=first.doc_type,
                   manufacturer=first.manufacturer, matches=matches)


def find(conn, *, today: date | None = None, doc_id: int | None = None) -> Found:
    """Every published document's unlinked matches, or one document's."""
    today = today or date.today()
    docs = [(r, refs) for r in conn.execute(_PUBLISHED, {"doc_id": doc_id}).fetchall()
            if (refs := _refs(r["value"]))]
    if not docs:
        return Found(missing=[], newer=[])

    # The picker's item set; twin of `web/link_checks.py`'s `owned`, kept inline.
    codes_for = manufacturers.item_codes_resolver(conn)
    codes = {m: set(codes_for(m)).union(
                 *(codes_for(b) for b in subcontractors.brands_listing(m)))
             for m in {r["manufacturer"] for r, _ in docs}}
    items: dict[str, list[dict]] = defaultdict(list)
    wanted = sorted(set().union(*codes.values()))
    for it in conn.execute(_ITEMS, (wanted,)).fetchall() if wanted else []:
        items[it["code"]].append(it)
    printed_by: dict[str, set[str]] = defaultdict(set)
    for d, refs in docs:
        printed_by[d["manufacturer"]].update(_key(r) for r in refs)

    linked = {(r["doc_id"], r["item_ref"]) for r in conn.execute(
        "SELECT doc_id, item_ref FROM item_document WHERE doc_id = ANY(%s)",
        ([d["doc_id"] for d, _ in docs],)).fetchall()}

    index: dict[str, _Index] = {}
    kept: list[tuple[dict, list[filed_matches.Match]]] = []
    for d, refs in docs:
        mfr = d["manufacturer"]
        idx = index.get(mfr)
        if idx is None:
            idx = index[mfr] = _Index(
                [it for c in codes[mfr] for it in items.get(c, ())], printed_by[mfr])
        best_of: dict[str, tuple[int, str]] = {}      # item_ref -> (order, printed)
        for printed in refs:
            for item_ref, kind in idx.match(_key(printed)):
                if (d["doc_id"], item_ref) in linked:
                    continue
                cand = (_ORDER[kind], printed)
                if item_ref not in best_of or cand < best_of[item_ref]:
                    best_of[item_ref] = cand
        # `explain` agrees with the index (`test_the_index_agrees_with_classify`),
        # so it finds every one; the filter is for its Optional return.
        matches = [m for i in sorted(best_of, key=lambda i: (best_of[i][0], i))
                   if (m := explain(best_of[i][1], i, idx.makers[i], idx.names[i]))]
        if matches:
            kept.append((d, matches))

    current: dict[tuple[str, str], list[Current]] = defaultdict(list)
    refs_kept = sorted({m.item_ref for _, ms in kept for m in ms})
    for r in conn.execute(
            "SELECT item_ref, type, doc_id, regulation, validity_from "
            "  FROM item_document_production WHERE item_ref = ANY(%s) "
            " ORDER BY item_ref, type, doc_id", (refs_kept,)).fetchall() if refs_kept else []:
        current[(r["item_ref"], r["type"])].append(
            Current(r["doc_id"], r["regulation"], r["validity_from"]))

    missing: list[Missing] = []
    newer: list[Newer] = []
    for d, matches in kept:
        rest = []
        for m in matches:
            cur = current.get((m.item_ref, d["type"]), [])
            m.covered = bool(cur)
            if m.kind in (EXACT, ZEROS) and cur and all(
                    outranks((d["regulation"], d["issued"]), (c.regulation, c.issued),
                             today=today) for c in cur):
                newer.append(Newer(doc_id=d["doc_id"], doc_type=d["type"],
                                   manufacturer=d["manufacturer"],
                                   regulation=d["regulation"], issued=d["issued"],
                                   match=m, current=cur))
            else:
                rest.append(m)
        if rest:
            missing.append(Missing(doc_id=d["doc_id"], doc_type=d["type"],
                                   manufacturer=d["manufacturer"], matches=rest))

    # The card's order of kinds (WORDS), as Filed, but maybe ours lists them.
    shown = {k: i for i, k in enumerate(WORDS)}
    missing.sort(key=lambda m: (shown[m.matches[0].kind], m.manufacturer, m.doc_id))
    newer.sort(key=lambda n: (n.manufacturer, n.doc_id, n.match.item_ref))
    return Found(missing=missing, newer=newer)
