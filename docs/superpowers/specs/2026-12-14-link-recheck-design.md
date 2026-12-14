# Link recheck: wrong links, missing links, newer documents on file

Design, 2026-12-14. Status: approved by Denis 2026-12-14. Not committed.

## 1. Why

Denis, 2026-12-14: catch wrong links, check everything (not a sample), make sure
items actually get their documents, and know whether the latest, most accurate
document is the one attached. The aim is finding wrong links to fix them, not an
error-rate figure: the 2026-09-14 ruling against the 200-link audit stands.

## 2. Goals, non-goals, anti-goals

Goals, four checks over the whole registry, repeated:

1. **Wrong item**: a published link whose document does not describe the item.
2. **Wrong maker**: the maker printed on the document is neither the linked brand,
   nor one of its aliases (Gebr. Brasseler is a KOMET alias in
   `playbooks/komet.json`), nor a subcontractor that brand lists.
3. **Missing link**: a published document prints the number of a BC item of its
   manufacturer, and that item is not linked to it.
4. **Newer on file**: a published document names an item, is not linked to it,
   and would outrank the item's current document of the same type under the
   currency rule (MDR first, then the newest `validity_from`; migration 072).

Non-goals:

- Looking outside for newer versions. Denis, 2026-12-14: "latest only check on
  file"; the Brave search test gave bad results.
- Fixing anything. Every check reports; a person fixes through the screens and
  decisions that exist (`gate.apply`).
- Sampling, or an error-rate figure.
- A new job type, a PRD change or a migration.

Anti-goals (would make this a failure even if it runs):

- **A list that cries wolf.** The 2026-11-09 per-link check (Haiku 5.5) raised 15
  of 200 real links, 13 of them false alarms. A finding list nobody trusts is worse
  than none, so the wrong-item check must pass a calibration gate (§ 5.2) before
  its findings are shown.
- **Re-reading what extraction already read, learning nothing.** Suggest items was
  retired on 2026-12-10 for that. The LLM check here must ask something extraction
  never asks: does this document describe *this* item, and who printed it.

## 3. What exists today (measured on the server, read-only, 2026-12-14)

| | |
|---|---|
| Published links | 14,453 on 812 documents |
| by basis | `mfr-scope` 7,769 links on 57 docs; `manual` 2,498 on 193; `ref-list` 2,463 on 323; `ref-item` 1,723 on 388 |
| Text layer | 542 docs (5.9M characters); scans 270 docs (878 pages) |
| `ref_list` evidence (the numbers extraction read) | 458 of 542 text docs, 187 of 270 scans |
| `manufacturer` evidence tier on published docs | T0 403 docs, T1 172, T2 272, T3 2 (a doc may carry several) |
| New published documents per month | Sep 513, Oct 195, Nov 5, Dec 99 so far (by `document.created_at`) |
| Rejected links | 1,988 on production documents, 467 on rejected ones |
| Missing items today (throwaway query, exact and leading-zeros matches only, so a floor) | 97 published documents print the numbers of 631 items of their own manufacturer that are not linked (543 MD). 596 of those items have no current document of that type at all. Mostly IVOCLAR (375) and GC EUROPE (143). 12 sampled matches name products of the document's own line (E.MAX numbers on Ivoclar declarations, GRADIA on GC); not checked against the PDFs |
| Newer on file today (same query) | 16 MD items have a published, unlinked document that would outrank their current one (e.g. docs 1895-1913, DoCs of 2022 against a current one of 2020). Filed documents: 0 |

Checks already live:

- **Link checks card on Today** (`web/link_checks.py`, 25 ms): a published link whose
  item carries a BC manufacturer code the document's manufacturer does not own,
  and published links under a document with no manufacturer. Blind to the right
  brand reached by the wrong maker (doc 165).
- **Filed, but maybe ours** (`web/filed_matches.py`, 130-155 ms): filed documents
  whose `ref_list` loosely matches a BC item of their manufacturer (kinds exact,
  zeros, prefix, suffix). Filed documents only.
- **/checkup** (private skill, last run 2026-11-18): dates, certificate chain,
  archive hash, and certificate scope on the whole-range documents (44 on the
  first run; 57 are published today) with 40 items sampled per document
  (Sonnet 5.5). No per-link check.
- The document page offers the add-items picker on `production` and `filed`
  documents (`web/app.py:3848`) and Remove on production links.

## 4. Approaches considered

- **A. Everything in /checkup**, run by hand. Smallest; Nataša never sees findings.
- **B. A pipeline job** on a schedule, findings table, Today card. Fully automatic;
  needs a job type, a PRD change, a migration and an invariant 12 ruling, and the
  wrong-item check is not yet trustworthy enough to show Nataša.
- **C. Split by whether a check needs an LLM.** Chosen by Denis, 2026-12-14.
  Missing link and newer on file are database lookups: they go on Today, live,
  free, fixed by Nataša. Wrong maker and wrong item need a reading: they go in
  /checkup, monthly, over everything, with Sonnet 5.5 (Denis, 2026-12-14).
  B stays the upgrade path once the LLM checks have held for a few runs.

## 5. Design

The two parts ship independently and get one plan each.

### 5.1 Part 1: two more sections on the Link checks card (app, no LLM)

**Missing items.** For each `production` document with a manufacturer that covers
specific items (`coverage_scope = 'group'`): exactly the documents the picker is
offered on, so every row can be fixed from the page it links to. Superseded
documents are left out (older by definition, and the picker refuses them); the
item set is the one the picker offers. Take its latest `ref_list` evidence, match it against the BC items of its manufacturer and
of the brands listing it as a subcontractor (`manufacturers.item_codes_resolver`
plus `subcontractors.brands_listing`, as Link checks does), with the matcher
`web/filed_matches.py` already uses. A match is a finding when the item has no
link to this document in any status. A rejected link means a person said no, so it
is never raised again. Each row says the match kind and whether the item already
has a current document of this type (as Filed, but maybe ours says COVERED).

**Newer on file.** A Missing items finding of kind exact or zeros moves to "Newer
on file" when the document would outrank the item's current document of the same
type (`item_document_production`) under the currency rule: MDR first, then the
newest `validity_from`. An undated document, or an undated current one, never
counts as newer. This answers "is the latest document attached" for documents
that name items. Filed documents are left to Filed, but maybe ours (0 newer ones
today, and listing them twice would split the same row across two cards).
Whole-range certificates need no extra check: GATE links a published one to every
MD item of its manufacturer (`app/handlers/gate.py`, C4 § 7b) and currency picks the
newest; an unpublished one waits on Review.

**Day one is a backlog, not a few rows.** The query in § 3 puts about 97 documents
and 631 items on the card the day it ships, most of them items with no document of
that type at all. One by one through the picker that is several hours for Nataša.
The 2026-12-04 ruling (no automatic re-check of filed documents) does not cover
published ones, so a one-off re-check of these 97 documents with Denis's go is an
option to clear the exact matches in bulk; the card then keeps the remainder.

**Decided, Denis 2026-12-14: re-check the documents first.** Dry run the same day
(read-only): exact matches only give 618 links on 93 documents (534 MD), and all
618 pass `item_picks.check_items`, the check `add-items` runs. The other 4 of the
97 documents had only leading-zero matches and stay for the card. Cause, read on
doc 584: VALIDATE ran 2026-09-28; the items it linked were in the mirror by
2026-09-25, the unlinked 644387 changed in the mirror on 2026-10-06. 614 of the 618
items changed in the mirror after their document was created; 8 rows come from a
number list re-read later. Method: one `gate.apply add-items` per document under
Denis's name, as the 2026-11-18 repairs were, rehearsed first on an hourly dump.
`add-items` writes `match_basis = 'manual'`, so these 618 links are excluded from
the "known right" calibration set in § 5.2 by their jobs. GATE queues no
`bc.push` itself; the nightly drift push (on, about 00:12 UTC) sends the changed
values the night after.

**Applied 2026-12-14** on Denis's go, after a rehearsal on the 11:07 UTC dump and a
backup: jobs 33518-33610, 618 links, all done; afterwards 0 exact matches missing.
Left for the card, measured on the server the same day (all four kinds, picker
item set): 1 exact (a three-character number), 14 leading zeros on 7 documents,
106 prefix on 28, 143 suffix on 46; 40 of the 264 already have a current document
of that type.

Sketch (existing card, existing style; values are illustrative, not measured; a
mockup comes first in the plan):

```
Link checks                                   23 to look at
  [existing: crossing manufacturer, no manufacturer]
  Newer on file: 4 items have a newer document that is not linked
    Doc 2210 (Ivoclar, DoC, 2026-03-01) names 0.602.0110, current DoC is 2024-11-05
  Missing items: 19 items printed on a published document, not linked
    Doc 45 (Ivoclar, DoC) prints 3 numbers of ours: 2 same number, 1 leading zeros
  Open the document and use "Find items this document covers..." to add them.
```

Speed: Link checks takes 25 ms. If the two sections add more than about 200 ms to
Today, the card loads after the page (htmx `load`), as `filed_matches.py` already
plans.

Docs in the same change: `docs/guide/pages/today.md` and `today.sl.md`, the
guide build, and a `docs/dev/limits.md` row for what it cannot see (published
documents with no `ref_list`: 84 text, 83 scans; rows extraction missed in its
reading).

### 5.2 Part 2: wrong maker and wrong item in /checkup (LLM)

**One call per published document**, Sonnet 5.5, Batch API, adaptive thinking.
The call gets:

- the document as PDF, so the model sees each page as an image as well as its
  text. Reading tables from extracted text was the largest false-alarm group on
  2026-11-09 (table column order, 7 of 13);
- the linked items: number, BC name, BC maker code, match basis, and for
  `ref-list` / `ref-item` links the evidence line that matched;
- the document's manufacturer with its aliases and listed subcontractors, so
  Komet = Brasseler is not raised (the second false-alarm group on 2026-11-09,
  5 of 13).

Whole-range documents (`mfr-scope`, 57 documents, 7,769 links) are asked per
product family (first word of the BC name, as /checkup does today), every family
rather than a 40-item sample. This replaces the current `SC` scope check.

The answer (structured output):

- the document's kind as the model sees it (declaration, certificate, manual,
  letter, other), so a manual or a letter bound to a whole range is still caught
  now that the `SC` check and its `wrong_document` verdict go;
- printed maker(s), each with page and verbatim quote;
- per item, or per family on whole-range documents: `describes`, `contradicted`
  or `cannot_tell`; `contradicted` carries page, quote and a one-line reason.

Only `contradicted` becomes a finding. `cannot_tell` is normal for manuals and
quality-system certificates and is counted, not listed.

Code, not the model, decides wrong maker: each printed name goes through the
alias table (`manufacturers.resolve_canonicals`, which reports a miss as a miss
rather than falling back to the raw string) and the brand's subcontractor list,
and a finding is raised only when it resolves to another manufacturer. A printed name that resolves to nobody is listed separately, rated
Low, as a missing alias rather than a wrong link. This keeps corporate-group
knowledge out of the model: group companies are kept apart on purpose
(`BrandCollision` in `app/playbooks.py`).

Findings join the report as `WM-<doc>` (wrong maker), `WI-<doc>` (wrong items,
with the count and the list) and `DK-<doc>` (the kind the model sees disagrees
with the stored type, or a whole-range document that is not a certificate or a
declaration), rated by the existing rules in `render.py`. Denis
picks IDs; fixes are sessions with his go, as today.

**Cache** keyed by content hash, the sorted set of linked items, and a prompt
version. A monthly run pays only for new or changed documents. A prompt change pays
for one full run again.

**Spend**: about $15 for the first full run (Batch API), $1-2 a month after, about
$1-2 for calibration. The earlier $10 assumed stored text for the 542 text
documents; sending their 2,588 pages as PDF adds about 4.4M input tokens. The
per-run cap goes from $3 to $20 for the first run, then back to $3.

**Calibration gate, before the first full run.** The 2026-11-09 planted set did
not survive (scratchpad). The labelled set comes from decisions people already
made on production, no new labelling:

- known wrong: links a person rejected as not covered, including doc 165's 246
  Komet links, doc 19's 1,245 Carl Martin links and the 3 VALO lights each on
  docs 1061 and 1063 (counts read on the server 2026-12-14);
- known right: links a person approved or added by hand and nobody changed since.
  Not clean: doc 96 was bound to 358 GC items by hand before it was repaired, so
  a contradiction on a known-right link gets read, not just counted.

Not every rejection means "wrong item" (some came with a retype or a newer
document), so the builder reads the reasons in the audit trail and keeps only the
ones that do. Docs 165 and 19 are whole-range; the set needs per-item wrong links
too (the other ~500 rejections on production documents), and results are reported
per match basis.

The unit is one verdict: a link, or a family on a whole-range document. No single
document may decide the result, so each document contributes at most 30 sampled
verdicts per side, and results are reported per match basis. Links kept as
"unsure" in the 2026-11-18 repairs (docs 312, 1983, 2004) are in neither set. Doc
19's rejections followed a Sonnet 5.5 reading (`SC-19`) that a person then
checked; it counts, capped like the rest, so Sonnet is not mostly scored against
itself.

Wrong maker gets its own bar, measured on the same run: at most 1% of documents
with only known-right links get a `WM` finding, and docs 1061 and 1063 must get one.

Target (proposal): `contradicted` on at least 80% of known wrong, and on at most
0.5% of known right. A full run asks about roughly 7,400 units (6,684 per-item
links plus 700 families on the 57 whole-range documents, measured 2026-12-14), so
0.5% is about 37 false findings a full run; the 2% first drafted would be about
150, too many to read. If the prompt
cannot reach it, ship wrong maker alone and drop wrong item again, as 2026-11-18
did.

## 6. Who acts

- Part 1: Nataša, on Today, through the document page (add items, Remove).
- Part 2: Denis, from the /checkup report, as today.

## 7. Decided by Denis (2026-12-14)

- Catch wrong links; check everything, no sampling.
- "Latest" means on file only.
- Approach C.
- Sonnet 5.5 for the LLM checks.

## 8. Calls I made (check these)

- All four checks report only; nothing links, unlinks or retypes.
- A rejected link is never raised again by Missing items.
- Newer on file covers published documents that name items; filed ones stay on
  Filed, but maybe ours; whole-range certificates are left to GATE and currency.
- Both new sections live on the existing Link checks card, not a new card.
- Whole-range documents are checked per product family, every family.
- The LLM reads the PDF (page images and text), not the stored text.
- Code decides wrong maker from the printed names; unresolvable names are a Low
  "missing alias" list.
- A document-kind verdict (`DK`) replaces the `SC` check's `wrong_document`.
- Missing items scans `production` group documents only, with the picker's item set.
- Calibration: one verdict is the unit, at most 30 per document per side, unsure
  families excluded; targets 80% / 0.5% for wrong item, 1% for wrong maker; the
  fallback is dropping wrong item.

Day-one backlog: decided, re-check first (§ 5.1).

## 9. Left to the builder

- How the Missing items matcher is shared with `filed_matches.py` (import or move).
- Rendering scans for the LLM call (PDF block or page images).
- Prompt wording, the structured-output schema, batching mechanics.
- Picking the calibration set from the audit trail.

## 10. Rough size

| Part | Human | Claude Code |
|---|---|---|
| 1. Today sections, tests, guide EN/SL | ~8 h | ~3 h |
| 2. /checkup LLM check, calibration, report | ~10 h | ~4 h |

Tests and docs are included in both columns. Part 2 also needs about an hour of
Denis's time to read the calibration result.
