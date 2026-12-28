# Weekly BC → CW sync, unattended

**Date:** 2026-12-09 · **Status:** built 2026-12-09 · **Replaces:** § 4 and
§ 5 of [the 2026-10-05 spec](2026-10-05-bc-weekly-sync-design.md) (its § 1 to
§ 3 stay true).

## Goal

Two-way sync on, and no item in Business Central carrying another item's link.
CW → BC has run daily since 2026-12-08 (`bc.push-drift`). This adds the other
direction. Denis's procedure: on the BC → CW sync, check each item's link; if
it is wrong, fix it and mark the item for the next push.

## 1. Wrong links, not empty ones

The sync compares every item's `pteWarehouseURL` with its own link and queues
a `bc.push` reset when it holds another item's link (2026-12-08). An empty link
is not wrong, it is empty, and is left alone (Denis, 2026-12-09). An item gets
its link the ordinary way, once we hold a document for it.

## 2. Unknown manufacturer code: one alert per run

A changed item whose BC manufacturer code has no `manufacturer_alias` row, or
only RESOLVE's own `self-seed` bare-code row, is counted `mfr_code_unknown` and
recorded as `manufacturer_code_unknown`. A non-dry run with any sends one
`alerts.notify` naming the codes and the fix. The item is still mirrored and
grouped (under the bare code): `regroup --manufacturer <code>`, after the
manufacturers step, undoes that.

## 3. The cron

`ingest.bc-weekly`, a tick beside the existing ten, polled every 6 h, once per
ISO week in `scheduler_run`: it fires on the first poll after Monday 00:00 UTC.
It enqueues the run a person started by hand:
`{"source": "bc_odata", "catalogue": "LJ", "ref": "<BC_BASE_URL>/allitems"}`,
priority `delta`, dedupe `ingest.run:sched:LJ:bc:{iso_week}`. Switch
`SCHEDULER_BC_INGEST_ENABLED` (default off), declared on `worker` and `web`;
it also needs `BC_BASE_URL`. A switched-off poll records nothing, so switching
on mid-week runs that week. No Run now button: `web` has no BC address.

## Not built, by decision

- Writing a link to an item whose link is empty (built and reverted the same
  day).
- A brake on the number of resets.
- ~~Manufacturer sync inside the cron: it stays the manual step 0, started by
  the alert.~~ **Reversed 2026-12-28.** This contradicted the 2026-10-05 ruling
  (manufacturers always before the items) and was never Denis's decision. SDI
  (10207) arrived as a bare code because of it. The items read now adds new
  manufacturers first (`app/manufacturer_sync.py`).
