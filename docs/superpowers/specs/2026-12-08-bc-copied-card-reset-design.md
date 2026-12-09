# Reset BC fields copied with an item card

**Date:** 2026-12-08 · **Status:** **superseded the same day, not built as
drawn.** Two plan reviews and a full BC read (1 copied card of 20,806) led Denis
to a simpler build: no table; INGEST compares the link and queues a `bc.push`
with `reset: true` (decisions.md 2026-12-08, PRD §1 INGEST Emits, `bc.push`
Logic). Kept for the analysis in §§ 1-2; §§ 3-5 describe the rejected design. · **Related:** [BC write-back design](2026-09-07-bc-writeback-design.md),
[weekly sync design](2026-10-05-bc-weekly-sync-design.md), Nataša's mail
"KOPIRANJE ARTIKLOV" (2026-12-07).

## 1. The problem

Dentalia creates a new item in Business Central by copying a similar one
(bioseal → biorepair). BC's copy dialog lets them choose fields, but our three
fields are not offered, so the copy carries all three:

| Field | Copied value | What it claims about the new item |
|---|---|---|
| `pteWarehouseURL` | `…/item/<bioseal>?k=…` | its documents are bioseal's |
| `pteValidDeclarationOfConformity` | bioseal's | a live DoC covers it |
| `pteValidCECertificate` | bioseal's | a live EC certificate covers it |

**Live case, read 2026-12-08:** `000 BCR1 000` BIOREPAIR CEMENT 0,5G has
`pteWarehouseURL` = `…/item/000%20BCS1%20000` (bioseal's) and
`pteValidDeclarationOfConformity` = `true`, the same as `000 BCS1 000` BIOSEAL.
It arrived as a new item in the 2026-12-08 sync.

Nothing corrects this today (code read 2026-12-08):

- INGEST maps six properties (`LJ_ODATA_PROFILE`, `app/adapters/source.py`) and
  never reads the three fields back.
- `bc.push` only considers items with at least one `item_document` link
  (`_CANDIDATES_SQL`), and `bc_fields.fields_for` returns `None` for an item the
  pipeline has not processed. A new item has no links, so it is never written,
  and bioseal's values stay on it until a document is linked to it.

## 2. Ruling

Denis, 2026-12-08: **auto-reset.** When the sync from BC sees an item whose URL
is not its own, the next push writes that item's own URL and `false` / `false`.

This is a deliberate exception to the `fields_for` rule "never write `false` for
an item nobody has checked". The exception holds because the values BC carries
are demonstrably not ours for this item. `false` / `false` with an empty URL is
also what BC shows for an untouched item: read on 2026-12-08, `allitems` record
`0.032.1703` has `''`, `False`, `False`. So the reset puts the item back into the
untouched state, plus its own link.

## 3. Design

### 3.1 Read: INGEST observes the URL

- `LJ_ODATA_PROFILE` gains `"bc_warehouse_url": "pteWarehouseURL"`. The property
  is on `allitems` (read 2026-12-08). `NormalizedRow` gains an optional
  `bc_warehouse_url: str | None = None`. The CSV and upload readers leave it
  `None`, which means "not observed", not "empty".
- **Foreign** means a non-empty URL that is not
  `bc_fields.warehouse_url(item_ref, base_url=…, link_key=…)` for that row's own
  `no`. That is one string comparison against the URL we would write, so a URL
  pasted by hand or one with a stale link key also counts. The ledger diff would
  already correct a stale key on a processed item, so that case is harmless.
- The check runs for **every** row, before the MD / non-MD / blank-class
  branches. A copied card from a non-device item carries the fields too, and an
  item with a blank class may not be mirrored at all.
- **Not part of the diff.** The URL is not added to `_DIFF_COLS`. Otherwise the
  first sync would mark every pushed item (6.128 on 2026-12-01) as changed and
  fan out a `resolve.group` for each.

### 3.2 Store: `bc_foreign_url`

A new table, migration 075:

```sql
CREATE TABLE bc_foreign_url (
    item_ref     text PRIMARY KEY,
    observed_url text NOT NULL,
    observed_at  timestamptz NOT NULL DEFAULT now(),
    via_job      bigint            -- soft ref, as everywhere
);
```

- Rows are the items whose BC URL was foreign at the **last applied** sync. A
  non-dry run upserts every foreign item it saw and, at the end, deletes the
  rows for items it read whose URL is no longer foreign. A dry run writes
  nothing and reports the count (`foreign_url`) and a sample.
- A table rather than a column on `item_mirror`, because an item with a blank
  class may be absent from `item_mirror`, and a column would need a write on
  every row every week.
- The access matrix in `dentalia-schema-sketch.md` gains the row: INGEST writes,
  `bc.push` and the web read.

### 3.3 Write: `bc.push` and its preview

`pending_changes` (bulk preview, drift cron) and `_push` share the change. Both
already call the same rule, and keep doing so:

- **Candidates:** `_CANDIDATES_SQL` adds `UNION` the `bc_foreign_url` items.
- **Values:** a new pure function, `bc_fields.reset_fields(item_ref, …)`, returns
  own URL, `False`, `False`. In both callers: if the item is unprocessed
  (`fields_for` is `None`) and has a live foreign row, it uses `reset_fields`.
  A processed item keeps `fields_for`.
- **A foreign row is live** while `observed_at` is later than the item's last
  **accepted** push in `bc_push_log`. After a successful write the row stops
  counting with no extra write, so `bc.push` stays a leaf that writes only its
  ledger. The next sync deletes the row, because BC then shows our URL.
- **Diff:** a live foreign row forces all three fields into `changed`, whatever
  the ledger says. The ledger records what BC accepted, not what BC holds now.
  For a processed item that someone overwrote by hand, the ledger would read
  "unchanged" forever.
- The once-a-day rule (decisions 2026-10-07) is unchanged.
- The ledger needs no new column: the reset rows look like any other push. The
  `/bc-push` preview shows a "copied card" count and a sample, so an operator
  sees why an item with no documents is being written.

### 3.4 When it actually reaches BC

The reset is written by whatever writes BC today:

- **Now:** a bulk apply at `/bc-push` after the weekly sync, or the button on
  the item page.
- **With the drift cron on** (`SCHEDULER_BC_PUSH_DRIFT_ENABLED`, off today): on
  the next daily run after the sync, with no one pressing anything.

Worst case with the weekly sync and the drift cron: a copied card is wrong in BC
for up to a week plus a day. Nataša's own sync click shortens that. She accepted
this on 2026-12-08.

### 3.5 Edge cases

| Case | Outcome |
|---|---|
| Copied from an item we never pushed (URL empty) | Not foreign; nothing to reset. The flags are whatever BC had |
| Copied item gets a document later | Becomes processed; `fields_for` takes over as for any item |
| Item number containing `/` | `warehouse_url` quotes with `safe=""`; the comparison uses the same function, so it matches |
| BC refuses the reset (4xx) | Ledger row with the status, no accepted push, so the row stays live and is retried the next day |
| 404 from `dataitems` | Counted `absent`, as today |
| Sync read with the CSV source | `bc_warehouse_url` is `None`: not observed, no rows inserted or deleted |
| Two items share one URL | Only the one whose number is not in the URL is foreign; the original keeps its URL |

## 4. Tests (real Postgres, table-driven)

- INGEST: own URL / empty / foreign / `None` × MD / non-MD / blank class →
  `bc_foreign_url` rows and the `foreign_url` count; dry run writes no row; a
  later run with our URL deletes the row; the URL never changes `changed`.
- `bc_fields.reset_fields`: exact values, quoting.
- `bc.push` / `pending_changes`: unprocessed + live foreign → three fields sent;
  unprocessed + stale foreign (accepted push after `observed_at`) → nothing;
  processed + live foreign → all three forced; refused reset → retried the next
  day; the preview and `_push` agree on the same fixture.
- `_RESET_TABLES` gains `bc_foreign_url`, and the guard test gains its `seeds`
  entry (`docs/test-infra.md` § 3).

## 5. Pieces and size

They ship in order; each one is safe alone.

| Piece | Files | Human | Claude Code |
|---|---|---|---|
| 1. Migration 075, profile, `NormalizedRow`, INGEST observation, tests | migration, `source.py`, `ingest.py`, tests | 4 h | 1,5 h |
| 2. `reset_fields`, candidates, live rule, forced diff, preview count, tests | `bc_fields.py`, `bc_push.py`, `web/bc_push_view.py` + template, tests | 5 h | 2 h |
| 3. Docs: handlers, limits, schema sketch, runbook, guide `bc-push` EN/SL + bundles | docs | 2 h | 1 h |
| **Total** | | **11 h** | **4,5 h** |

Piece 1 alone only observes: it fills the table and the count, and writes
nothing to BC. Piece 2 starts the writes.
