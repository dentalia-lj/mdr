# Link recheck Part 1 (Missing items, Newer on file) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Two more sections on Today's Link checks card: items a published document prints but is not linked to ("Missing items"), and the subset where that document would become the item's current one ("Newer on file").

**Architecture:** A new read-only module `web/unlinked_items.py` scans `production` group documents with a manufacturer, matches their latest `ref_list` against the picker's item set with the matcher `web/filed_matches.py` already uses, and drops every item linked to the document in any status. Exact and leading-zero matches that would outrank the item's current document move to Newer on file. The card renders both under the existing two checks. If the module costs more than 200 ms on the server, the whole card loads after the page.

**Tech Stack:** Python 3.12, psycopg 3 (raw SQL), FastAPI + Jinja + HTMX, pytest against real Postgres.

**Spec:** `docs/superpowers/specs/2026-12-14-link-recheck-design.md` § 5.1 (Part 1). Part 2 (§ 5.2) is a separate plan.

## Global Constraints

- Read-only: nothing in this plan writes to the registry or queues a job (spec § 2 non-goals; `test_today_writes_nothing` must stay green).
- No new job type, no PRD change, no migration (spec § 2).
- Documents scanned: `status = 'production'`, `coverage_scope = 'group'`, `canonical_manufacturer IS NOT NULL`. Not filed (left to Filed, but maybe ours), not superseded, not whole-range (spec § 5.1, § 8).
- Item set: the manufacturer's codes from `manufacturers.item_codes_resolver` plus those of every brand in `subcontractors.brands_listing(manufacturer)`, the expression `web/link_checks.py` uses.
- An item linked to the document in ANY status (production, staged, rejected, retracted) is never raised. "A rejected link means a person said no, so it is never raised again" (spec § 5.1).
- Only the latest reading counts: `ref_list` evidence `ORDER BY extract_rev DESC, id DESC LIMIT 1`.
- Newer on file: kinds `exact` and `zeros` only. Rule: MDR first, then the newest `validity_from`. "An undated document, or an undated current one, never counts as newer" (spec § 5.1). An issue date after today counts as undated (migration 072).
- Speed: "If the two sections add more than about 200 ms to Today, the card loads after the page (htmx `load`)" (spec § 5.1).
- UI change: mockup approved by Denis before any template change; guide EN and SL plus `python3 scripts/build-guide.py` in the same change (CLAUDE.md).
- Tests only through `./scripts/test.sh`; full suite once before each commit (CLAUDE.md).
- Commit messages carry no Claude or AI attribution and no `Co-Authored-By` line (Denis's standing rule). Specs, plans and the mockup are not committed without Denis's yes. No push, no deploy without Denis's yes.
- Copy: no em-dashes, no emojis.

## Review Focus

- A document whose `ref_list` evidence is not a JSON list, or a list with non-strings (both exist in production): skipped or filtered, never a 500 on Today. Test in Task 1 (`test_a_reading_that_is_not_a_list_is_skipped`).
- An item whose current document of the type is several same-rank documents (docs 1897 and 1911, both MDR 2022-03-18, seen 2026-12-14): Newer on file must beat every one of them, and the row names them all. Test in Task 1 (`test_newer_must_beat_every_current_document`).
- One printed number matching several items, or one item matched by several printed numbers: each item appears once per document, under its strongest kind. Test in Task 1 (`test_an_item_matched_twice_is_listed_once_under_its_strongest_kind`).
- Today with nothing to report (all four sections empty) and Today on an empty database: the card still says what was checked, no empty headings. Test in Task 3 (`test_link_checks_say_nothing_about_empty_sections`), plus the existing `test_today_renders_on_an_empty_database`.
- Many rows (264 items on about 80 documents on 2026-12-14): the card shows a bounded number of rows and says how many more. Test in Task 3 (`test_the_missing_items_section_folds_after_ten_documents`).

---

### Task 1: `web/unlinked_items.py`, the data behind both sections

**Files:**
- Create: `web/unlinked_items.py`
- Create: `tests/test_unlinked_items.py`
- Modify: `tests/test_web_import_closure.py:133-136` (add `"web.unlinked_items"` to `WEB_MODULES`, keeping the list sorted)
- Modify: `docs/dev/web.md:36-37` (one row for the new module, after `web/filed_matches.py`)
- Modify: `docs/dev/limits.md` § Deliberately not built (one row)

**Interfaces:**
- Consumes (existing, `web/filed_matches.py`): `EXACT, ZEROS, PREFIX, SUFFIX`, `WORDS`, `_ORDER`, `_ITEMS` (SQL, takes a list of codes), `_Index(items, printed)` with `.match(key) -> list[(item_ref, kind)]`, `.names`, `.makers`, `_key(str) -> str`, `_refs(value) -> list[str]`, `explain(printed, item_ref, mfr_ref, name) -> Match | None`, `Match` (has `.covered`). Import, do not move (spec § 9 leaves it to the builder; one home for the matcher keeps `test_the_index_agrees_with_classify` the only guard it needs).
- Produces:

```python
class Current(NamedTuple):
    doc_id: int
    regulation: str | None
    issued: date | None

@dataclass
class Missing:                      # one document, its unlinked matches
    doc_id: int
    doc_type: str
    manufacturer: str
    matches: list[filed_matches.Match]   # strongest kind first, then item_ref
    @property
    def counts(self) -> dict[str, int]: ...  # kind -> n, WORDS order, zero kinds left out
    @property
    def covered(self) -> int: ...            # matches whose item has a current doc of doc_type

@dataclass
class Newer:                        # one item this document would become current for
    doc_id: int
    doc_type: str
    manufacturer: str
    regulation: str | None
    issued: date
    match: filed_matches.Match
    current: list[Current]          # the item's current documents of doc_type, doc_id order

@dataclass
class Found:
    missing: list[Missing]          # order: strongest kind (WORDS order), manufacturer, doc_id
    newer: list[Newer]              # order: manufacturer, doc_id, item_ref
    @property
    def missing_items(self) -> int: ...   # sum of len(m.matches)
    @property
    def problems(self) -> int: ...        # missing_items + len(newer)

def outranks(doc: tuple[str | None, date | None],
             current: tuple[str | None, date | None], *, today: date) -> bool: ...
def find(conn, *, today: date | None = None) -> Found: ...   # today defaults to date.today()
```

- [ ] **Step 1: Write the failing tests** in `tests/test_unlinked_items.py`

Helpers copied from `tests/test_filed_matches.py` (`_maker`, `_item`, `_refs`), plus `_doc(conn, manufacturer, *, status="production", doc_type="DoC", regulation="MDR", issued="2024-01-01", scope="group")` and `_link(conn, item_ref, doc_id, *, status="production", basis="ref-item")`. Every seeding helper takes `conn` (docs/test-infra.md § 3).

```python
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
```

DB tests (names and what each asserts):

- `test_a_published_document_lists_an_item_it_prints_and_does_not_link`: maker ACMECO/901, items `541440` and `541441`, doc prints `["541440", "541441"]`, `541441` linked production. `[(m.doc_id, [x.item_ref for x in m.matches]) for m in found.missing] == [(doc, ["541440"])]`, `found.missing[0].matches[0].kind == EXACT`, `found.missing[0].counts == {EXACT: 1}`, `found.newer == []`.
- `test_a_link_in_any_status_keeps_the_item_off` (parametrize `production, staged, rejected, retracted`): the only printed item linked in that status gives `missing == []` and `newer == []`.
- `test_only_published_group_documents_with_a_manufacturer_are_scanned` (parametrize: `status` in `filed, superseded, staged, rejected`; `scope="manufacturer"`; manufacturer `None`): `find(conn).missing == []`.
- `test_a_listing_brands_items_count`: monkeypatch `subcontractors._loaded` as `tests/test_web_today.py::test_link_check_accepts_listing_brand_items` does (KOMETCO lists WOODCO); a WOODCO document printing KOMETCO's item number lists it.
- `test_another_manufacturers_item_is_not_compared`: same number under another maker's code gives nothing.
- `test_only_the_latest_reading_counts`: rev 1 prints `541440`, rev 2 prints `541441`; only `541441` listed.
- `test_a_reading_that_is_not_a_list_is_skipped`: evidence value `'"541440"'` and `'{"a": 1}'` give nothing and no error.
- `test_an_item_matched_twice_is_listed_once_under_its_strongest_kind`: doc prints `"0541440"` and `"541440"` for item `541440`: one match, kind `EXACT`.
- `test_covered_counts_items_with_a_current_document_of_the_type`: item already current under another DoC dated later; a second item current only under an IFU. `covered == 1`, `matches[0].covered` per item.
- `test_a_newer_dated_document_moves_to_newer_on_file`: item current under MDD DoC 2020-01-01; doc (MDR DoC 2024-01-01) prints it. `missing == []`, `newer[0].match.item_ref == item`, `newer[0].current == [Current(old, "MDD", D(2020,1,1))]`.
- `test_newer_must_beat_every_current_document`: item current under two MDR DoCs of 2022-03-18; a 2023 MDR doc moves to newer with both in `current`; a 2022-03-18 one stays in missing.
- `test_a_prefix_or_suffix_match_never_moves_to_newer`: printed `135.113-ET` for item `135.113`, doc newer than the current one: stays in `missing`, kind `SUFFIX`.
- `test_an_undated_document_stays_in_missing`: doc `issued=None`, item current under a dated MDD: in `missing`, not `newer`.
- `test_found_counts`: two documents, 3 + 1 missing matches and 1 newer: `missing_items == 4`, `problems == 5`.

- [ ] **Step 2: Run them to see them fail**

Run: `./scripts/test.sh tests/test_unlinked_items.py`
Expected: collection error, `ModuleNotFoundError: No module named 'web.unlinked_items'`.

- [ ] **Step 3: Implement `web/unlinked_items.py`**

Module docstring in the style of `web/link_checks.py`: what it answers, the rule for each section, the spec path, that it writes nothing. Shape of `find`, in this order (one read per table, as `filed_matches.find` does):

1. Documents: a `_PUBLISHED` query in this module, shaped like `filed_matches._FILED` (same latest-`ref_list` lateral join) but with `d.status = 'production'`, selecting `d.regulation` and `d.validity_from AS issued`, without `_FILED`'s `NOT EXISTS (... item_document ...)` line and without its `doc_id` parameter. Skip documents whose `_refs(value)` is empty.
2. Owned codes per manufacturer: `set(codes_for(m)).union(*(codes_for(b) for b in subcontractors.brands_listing(m)))` with `codes_for = manufacturers.item_codes_resolver(conn)`. Inline, with a comment naming `web/link_checks.py` as the twin (kept inline so the module runs against the deployed `link_checks` for the measurement in Step 6).
3. Items: `filed_matches._ITEMS` over the union of codes; one `_Index` per manufacturer built with that manufacturer's printed keys, as `filed_matches.find` does.
4. Links: `SELECT doc_id, item_ref FROM item_document WHERE doc_id = ANY(%s)` over the scanned documents, any status.
5. Per document: best `(order, printed)` per item over all printed numbers, dropping linked items; `explain(...)` for each kept item.
6. Current documents: `SELECT item_ref, type, doc_id, regulation, validity_from FROM item_document_production WHERE item_ref = ANY(%s)` over the kept items. Set `Match.covered` as `filed_matches._mark_covered` does.
7. A kept match of kind `EXACT` or `ZEROS` whose item has current documents of `doc_type`, and for which `outranks((regulation, issued), (c.regulation, c.issued), today=today)` holds for EVERY one of them, becomes a `Newer`; the rest stay on the document's `Missing`. A document left with no matches is not listed.

`outranks`: both dates present and `<= today`, else `False`; then compare `(regulation == "MDR", issued)` tuples, strictly greater.

- [ ] **Step 4: Run the tests**

Run: `./scripts/test.sh tests/test_unlinked_items.py tests/test_filed_matches.py tests/test_web_import_closure.py`
Expected: all pass.

- [ ] **Step 5: Docs rows**

`docs/dev/web.md`: a row for `web/unlinked_items.py` (line count, what `find` returns, the two rules, the server timing from Step 6, read-only). `docs/dev/limits.md`, Deliberately not built: "Missing items on a published document with no `ref_list`" | `web/unlinked_items.py` reads only `ref_list` evidence | "84 text and 83 scanned published documents had none on 2026-12-14 (spec § 3); numbers extraction missed in its reading are not seen either. Part 2 of the spec reads the PDF itself". Re-measure the 84/83 on the server (read-only) before writing them; write what you measure.

- [ ] **Step 6: Measure on the server, read-only**

Run from the repo root (runs the new module inside the deployed web container, as the `dentalia_api` role Today uses):

```bash
{ echo 'import sys, types'
  echo "src = $(python3 -c 'import json; print(json.dumps(open("web/unlinked_items.py").read()))')"
  cat <<'PY'
m = types.ModuleType("web.unlinked_items"); sys.modules[m.__name__] = m; exec(src, m.__dict__)
import time
from app import db
from app.config import load_config
conn = db.connect(load_config().api_database_url)
for _ in range(3):
    t = time.perf_counter(); f = m.find(conn); ms = (time.perf_counter() - t) * 1000
    print(f"{ms:.0f} ms: {len(f.missing)} documents, {f.missing_items} items missing; {len(f.newer)} newer")
PY
} | ssh -o BatchMode=yes -o ForwardAgent=no dentalia 'docker exec -i $(docker ps --format "{{.Names}}" | grep -m1 compliance-web) python -'
```

Expected: about 264 items in total on about 80 documents (spec § 5.1, measured 2026-12-14; a BC sync since may move it). Record the slowest of the three timings: above 200 ms means Task 3 Step 5 applies. Also print 10 `Missing` and all `Newer` rows (doc, manufacturer, printed, item, name, kind, covered) for the mockup.

- [ ] **Step 7: Full suite, then commit**

Run: `./scripts/test.sh`
Expected: all pass.

```bash
git add web/unlinked_items.py tests/test_unlinked_items.py tests/test_web_import_closure.py docs/dev/web.md docs/dev/limits.md
git commit -m "today: find items a published document prints but does not link"
```

---

### Task 2: Mockup, approved by Denis before any template change

**Files:**
- Create: `docs/superpowers/specs/2026-12-14-link-recheck-mockup.html` (not committed without Denis's yes)

- [ ] **Step 1: Build the mockup**

Static HTML in the style of `docs/superpowers/specs/2026-12-09-review-suggest-items-mockup.html` (inline CSS with the site's variables). The Link checks card as it renders today, with the two new sections under the existing two, using the real rows from Task 1 Step 6. Start from the spec § 5.1 sketch: a Newer on file line per item ("Doc N (maker, type, date) names X, current DoC is date"), a Missing items line per document with its kind counts, the "Find items this document covers…" hint, and the heading count including both. Reuse the `match-chip` look of Filed, but maybe ours for kinds. Dates as the card prints them (`day` filter: "1 Jan 2024"). Show the folded state for more than 10 documents.

Name the section headings so they do not read as Today's existing "Missing" list (items with no document): propose wording in the mockup and point Denis at it.

- [ ] **Step 2: Show it to Denis and wait**

Gate: Task 3 does not start until Denis approves the mockup. Write down every wording change he asks for; Task 3's test strings follow the approved mockup, not this plan where they differ.

---

### Task 3: The card, wired into Today, and the guide

**Files:**
- Create: `web/templates/_today_links.html` (the Link checks card, moved out of `today.html` and extended)
- Modify: `web/templates/today.html:121-160` (replace the card with `{% include "_today_links.html" %}`, or the lazy placeholder of Step 5)
- Modify: `web/app.py:4804-4838` (`today`: `ctx["unlinked"] = unlinked_items.find(conn)`; docstring line for the new sections)
- Modify: `tests/test_web_today.py:905-990` (helper `_links_card`, the five existing link-check tests switch to it, new tests)
- Modify: `docs/guide/pages/today.md:81-96`, `docs/guide/pages/today.sl.md` (same section), plus the built bundles from `scripts/build-guide.py`

**Interfaces:**
- Consumes: `unlinked_items.find(conn) -> Found` (Task 1); `links` (`link_checks.Checks`) as today.
- Produces: template context key `unlinked`; card section `id="today-links"`, unchanged.

- [ ] **Step 1: Write the failing web tests**

Helper, so every link-check test works whether or not the card is lazy:

```python
def _links_card(client) -> str:
    section = _section(client.get("/").text, "today-links")
    if 'hx-get="/today/link-checks"' in section:
        section = _section(client.get("/today/link-checks").text, "today-links")
    return section
```

Seed with the Task 1 helpers' SQL (production group document with `canonical_manufacturer`, `ref_list` evidence). Strings below are the spec sketch's; use the approved mockup's where they differ.

- `test_link_checks_list_an_item_a_published_document_prints_and_does_not_link`: card text contains `"1 to look at"`, `"Missing items"`, `f"Doc {doc_id}"`, the manufacturer, `"1 same number"`; `href="/documents/{doc_id}"` in the section; the hint names "Find items this document covers".
- `test_link_checks_list_a_newer_document_on_file`: item current under an MDD DoC 2020-01-01, MDR DoC 2024-01-01 prints it: `"Newer on file"`, the item number, `"1 Jan 2020"` and `"1 Jan 2024"` (dates through the `day` filter, `web/words.py:356`); the item is not also under Missing items.
- `test_the_heading_counts_all_four_checks`: one crossing link, one missing item, one newer item: `"3 to look at"`.
- `test_link_checks_still_say_every_published_link_matches_beside_missing_items`: no crossing or unowned links, one missing item: both `"All 1 published link matches"` and `"Missing items"` in the card.
- `test_link_checks_say_nothing_about_empty_sections`: a clean registry: no `"Missing items"`, no `"Newer on file"`.
- `test_the_missing_items_section_folds_after_ten_documents`: 12 documents with one missing item each: 10 document lines and `"and 2 more documents"` (or the mockup's fold).

- [ ] **Step 2: Run them to see them fail**

Run: `./scripts/test.sh tests/test_web_today.py`
Expected: the six new tests fail; the five existing link-check tests pass through `_links_card`.

- [ ] **Step 3: Implement the card**

Move the card from `today.html` into `_today_links.html` unchanged, then add the two sections below the existing two as the approved mockup shows. Heading count: `links.problems + unlinked.problems`. The "All N published links match…" sentence keeps its condition on the two old checks only (`links.crossing_links + links.unowned_links == 0`), so it still shows beside Missing items. Kinds through the `chip` macro of `_filed_match.html` (`{% import "_filed_match.html" as fm %}`, as `today.html` does). Add `"unlinked": unlinked_items.find(conn)` to `today()`'s context and import `unlinked_items` beside `link_checks` at `web/app.py:145`.

- [ ] **Step 4: Run the tests**

Run: `./scripts/test.sh tests/test_web_today.py tests/test_web.py`
Expected: all pass.

- [ ] **Step 5: Only if Task 1 Step 6 measured above 200 ms: load the card after the page**

Test first, in `tests/test_web_today.py`:

- `test_the_link_checks_card_loads_after_the_page`: `GET /` has a `today-links` section with `hx-get="/today/link-checks"` and `hx-trigger="load"`, and does not contain `"Missing items"`; `GET /today/link-checks` returns the card.

Then: route `GET /today/link-checks` in `web/app.py` beside `today()`, rendering `_today_links.html` with `links` and `unlinked` (both reads move out of `today()`); `today.html` gets `<section class="card today-list" id="today-links" hx-get="/today/link-checks" hx-trigger="load" hx-swap="outerHTML"><h2>Link checks</h2><p class="hint">Checking…</p></section>`. Run `./scripts/test.sh tests/test_web_today.py tests/test_web.py`; expected all pass. If 200 ms or less, skip this step and say so in the commit message body.

- [ ] **Step 6: Check it in a browser**

Run the local `web` service (`docker compose up -d web`) on a database where the card has rows: the local `rehearsal_recheck_before` copy of production (2026-12-14, 11:07 UTC dump) if it is still there, else seed one document of each section by hand. Open `/` and compare the card with the approved mockup at desktop and phone width (the `ui-verifier` agent does this). Fix differences before going on.

- [ ] **Step 7: The guide, both languages**

`docs/guide/pages/today.md` § Link checks: two rows in the table (Missing items, Newer on file: what each line means, what you do: open the document, "Find items this document covers…", tick the item if it is the product printed; for a newer document, adding the item makes it the current one). Extend the "It cannot see" paragraph with the limits row of Task 1 Step 5. Add both terms to § Words the screen uses. The same in `today.sl.md`, in Slovene, matching the existing Slovene section. Then:

Run: `python3 scripts/build-guide.py`
Expected: it rebuilds the bundles without error; `git status` shows the two `.md` files and their built HTML.

- [ ] **Step 8: Full suite, then commit**

Run: `./scripts/test.sh`
Expected: all pass (includes `tests/test_docs_sets.py` for the EN/SL pairing).

```bash
git add web/templates/_today_links.html web/templates/today.html web/app.py tests/test_web_today.py docs/guide/
git commit -m "today: Missing items and Newer on file on the Link checks card"
```

Deploy is not part of this plan: it needs Denis's yes (push first, then pull and `./scripts/deploy.sh` on the server, `docs/dev/deployment.md`).
