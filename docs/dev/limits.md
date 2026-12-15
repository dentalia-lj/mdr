# Limits

**Status:** live. Every entry verified against the tree on 2026-08-31.

What the system does not do. Split into things that are **deliberately not built
yet**, things that are **built but not wired**, things that **look configurable
and are not**, and rules that are **enforced in code rather than by the
database** — the last group being where a schema-level assumption will bite you.

This file exists so a developer stops looking. If something here becomes untrue,
delete the row.

## Deliberately not built

| Thing | Where it stops | Note |
|---|---|---|
| Automatic linking of a subcontractor's documents | `subcontractor` flag, `app/handlers/gate.py`, caps at staged | Deliberate (spec 2026-11-13 § 2): about ten makers, about 60 items. A person ticks the items on Review. BC's "Šifra proizvajalca (primarni)" (077-A Sure Dent, 077-B Woodpecker) is not mirrored, and Komet's SPECIFIKACIJA is not imported |
| An unlisted subcontractor through a brand's group | `_issuer_not_brand`, `app/handlers/gate.py` | A printed issuer that resolves to nothing binds the group's brand as before. Adding the name to the brand's `subcontractors` list closes it |
| A group company's certificate on the whole brand | aliases, e.g. DeguDent under DENTSPLY | Stays an alias and binds the brand's range when its issuer was read. None did wrongly on 2026-11-13 |
| Currency between a brand's and its subcontractor's certificate | `item_document_production` (migration 072) | On the items a person ticks, the two EC certificates compete by date. Who the legal manufacturer is (Komet or Sure Dent) is Nataša's call |
| Issue date on a filed document's Add items | `document_add_items`, `web/app.py`, refuses; GATE's `_require_issue_date` is the backstop | The document page has no date field. 8 filed documents had no issue date on 2026-11-12. Since 2026-11-16 GATE accepts `issue_date` + `issue_date_source` with `add-items` on such a document, but only a developer can send it (`dentalia enqueue`); a date field in the picker is the follow-up `filed-undated-date-field` |
| Printed, not linked on a published document with no number list | `web/unlinked_items.py` reads only the `ref_list` evidence | On 2026-12-14, 96 text and 191 scanned `production` documents covering specific items had no `ref_list` reading (85 and 82 of those with a published link), and a number extraction missed in its reading is not seen either. Part 2 of `docs/superpowers/specs/2026-12-14-link-recheck-design.md` reads the PDF itself |
| Setting aside a Printed, not linked line that is not ours | `web/unlinked_items.py` drops an item only when it has a link to the document in some status; nothing creates a rejected link for an item that was never linked | A line whose number is another product (a suffix match, most likely) stays in Today's Printed, not linked list. The spec (2026-12-14-link-recheck § 5.1) relies on rejected links and names no way to say no to an unlinked item |
| Drive archive | `GoogleDriveStore.put`, `app/adapters/storage.py:73`, raises | Blocked on gap **G7**: service-account vs OAuth and the root folder are client input. When G7 lands only this class changes — handler, path logic and tests are untouched (invariant 11) |
| BC OData ingest | `BcApiAdapter.read`, `app/adapters/source.py`, raises unless a client or records are injected | **Partly corrected 2026-09-14.** A real client IS built when `BC_BASE_URL` is set (`app/handlers/ingest.py`), so a CLI `enqueue ingest.run` whose `ref` is an absolute OData URL reaches the endpoint (the `BC_*` keys reach `worker` since 2026-09-24); with `BC_BASE_URL` empty it raises. The read is live from the CLI; two residues remain: (1) the `/ingest` FORM sends `ref` as `{company, delta_since}` and nothing turns that into a URL, so the browser option cannot work and dead-letters (`[ingest-bc-odata-always-fails]`); (2) no `$filter` is ever built, so `delta_since` is inert and every run is a full read. `LJ_ODATA_PROFILE`'s `manufacturer_raw` read the wrong property until 2026-09-25; it is `manufacturerCode`, measured on live BC that day. The endpoint is reachable only from the server's address (allowlist), over plain HTTP by ruling, with NTLM inside `Negotiate` (measured 2026-09-24). **Proven live 2026-10-02**: a full read (dry run, job 23729) took ~4 min for 20.027 items; **applied 2026-10-06** (job 23784, 20.039 items). **Nothing schedules it**: the weekly sync is run by hand ([runbook](../runbook.md#business-central-weekly-sync-and-the-first-write)) until the cron in [the 2026-10-05 spec](../superpowers/specs/2026-10-05-bc-weekly-sync-design.md) is approved and built. See [`../2026-09-03-bc-api-integration.md`](../2026-09-03-bc-api-integration.md) and [deployment.md](deployment.md) § 6.4 |
| Live T1 name adjudication (RESOLVE) | `_default_adjudicator`, `app/handlers/resolve.py:262`, raises | Followup `resolve-t1-ranking`. A second, separate unwired ranker. The caller records `t1_error` and keeps the suggestion, so work is never lost — an un-adjudicated item stages its candidate cluster for a human instead |
| C4 manufacturer binding at RESOLVE time | `_apply_manufacturer_bindings`, `app/handlers/resolve.py:248`, is inert and returns 0 | Followup `resolve-c4`. **The job-type handbook describes this as built** — "a newly-resolved item receives the mfr-scope link at RESOLVE time" — and it is not. Invariant 1 forbids RESOLVE writing `item_document`, so the link write is a GATE responsibility. RESOLVE's real contribution to C4 is the canonicalization above it |
| Removing one item from a whole-range certificate | `_apply_link_decision` and `_removal_targets` raise unless `coverage_scope = 'group'`; the UI offers no Remove | Ruled out 2026-11-09. Picking one item out of thousands is not a real task, BC ignores these links, and a wrong certificate is rejected as a whole. |
| Resolving a retyped DoC's own forward `cert_doc_id` | `_apply_retype`, `app/handlers/gate.py`, sets the citation backwards (declarations that cite the document's certificate number now point at it) but does not resolve the forward pointer a document that becomes a DoC carries to the certificate it cites | That forward resolver is VALIDATE's and a retype does not run it, and a later reading does not either: on a held document `route-held` takes none of the reading's pointers (`cert_doc_id` included). The DoC gets its pointer only when the certificate it cites is itself gated again on a path that runs `_backresolve_here`, which points citing declarations at it (every `gate.candidate` path except a reading kept by `_kept`, for example on a published certificate). Spec 2026-11-12; corrected after final review |
| Change type on a published document | `app.retype.problems` refuses anything not `staged` (`not-staged`); the Review button is drawn on staged documents only | Reject it, then Reopen it (`gate.apply reopen`), then Change type. Deliberate: a published document has production links and consumers, and a retype never publishes and never touches a production link. Spec 2026-11-12 |
| Machine links on a document whose scope a person set | `gate.candidate` `_route_held`: once `coverage_scope` carries T3 evidence (retype or an edit), no reading publishes, links or re-routes it | The `route-held` disposition, [handlers.md](handlers.md#gatecandidate). A reading still lands its unheld fields on a `staged` document and is kept without links on any other status. A person adds items with `add-items`, which the web offers and accepts only on a document that covers specific items (`web/app.py` `_picker_doc`, `coverage_scope = 'group'`). So a published whole-range document whose scope Change type set keeps the items `bind-manufacturer` linked on the day it was approved: an item that joins the catalogue later is not linked by a reading (held) and cannot be added by hand. Denis's ruling (published held-scope documents get no machine links) stands; extending such a binding to new catalogue items is a follow-up. Final review 2026-11-12 |
| Item links for a blank-class manufacturer | `_derive_mfr_scope_links` filters on `md_flag IS TRUE`, so an item whose BC device class is blank gets NO link | Ruling `[mfr-bind-empty-class]` (Denis, 2026-08-27): a blank class means UNKNOWN, not "not a device", so guessing a link is worse than writing none. Since migration 053 the bind itself still happens — `document.canonical_manufacturer` records the decision and the links follow when the class is filled in. Live at the time of writing: 4265 items `TRUE`, 11693 `NULL`, 0 `FALSE` |
| A text layer of shifted letters, to the doc-class call | `tiers._unreadable` sends pages 1-2 to the image doc-class call when under 30% of their printed characters are letters (fonts that map glyphs to arbitrary codes: 10 certificates production holds, 8 of which Haiku 5.5 refused as unreadable). A font that maps letters to other letters (Euronda's declarations read ":MEHIPPř%VXMKM...") passes the cut, and the text call reads noise | Measured 2026-10-13 on the 398 files T0 leaves `unknown` that reach the text call: the text call accepted every such Euronda file in the measured set, from the readable half of the page. A cut on real words would catch them and is not built ([extraction.md](extraction.md)) |
| The archive gate skips `backfill.scan` | `archiving.is_document` is called by FETCH and UPLOAD (form + handler); `backfill.py`'s two `store.put` sites are not | Deliberate, 2026-09-02. `email_poll._is_pdf` already checks bytes on its own (a wider 1024-byte window, because a mail attachment may carry a preamble), so BACKFILL is the only unguarded writer left. Gating it fails 31 tests in `tests/test_backfill_handler.py`, which use opaque bodies (`b"AAAA"`) as corpus PDFs on purpose; the corpus is a trusted SFTP dump, not the open web, and EXTRACT refuses a non-document anyway. Followup `[gate-covers-only-backfill]` |
| Hiding operator PAGES from a non-operator | The menu drops the collapsed **Operator** block for a login outside `web.operator_users` (`web/templates/_pulse.html`, via the `is_operator` Jinja global), and no PAGE changes: `/status`, `/dead`, `/pipeline`, `/playbooks`, `/onboarding`, `/data-quality`, `/audit`, `/scheduler`, `/bc-push` and `/api-reference` all answer that login by URL. Their write routes do not | D3 as written: hidden from the menu, still reachable if you type the address. The risky writes it names ARE refused since P5b (2026-09-15), by `web/access.py::operator_guard` as a route dependency, and fix round 1 the same day widened that to the writes sitting beside them: the playbook revert, probe and crawl, the four onboarding writes, and the two `/dead` per-cause re-runs. That is the whole of the refusal: the pages themselves stay open on purpose. With `operator_users` empty — everywhere today — every login is an operator, sees the block and is refused nothing |
| Refusing the OFFICE's own failure buttons | `dead_retry_timeouts` and `dead_search_again` (`web/app.py`) answer any staff login, by design. The per-cause controls beside them do not: `dead_rerun_group` and `dead_rerun` carry `require_operator` since 2026-09-15, and `web/templates/dead.html` has hidden their buttons from a non-operator since P5a, so the page offers no button it would refuse | D6 as written: "office logins get 'took too long' only. Operators get everything." Trying a supplier timeout again and searching again for a dead address ARE the office's work, and Today posts to both of them, so a guard there would break the Failed split's whole point. Re-queueing work whose cause is still unfixed is the operator half, and it is now refused rather than only hidden |
| "Ask the manufacturer" from Missing documents | A `/missing` card offers upload, two outside links and **Search again**; nothing on it writes to a manufacturer | Out of scope of the office UI redesign (spec § 5, § 11): it needs a new `email.request` reason, which is a handler change. Before a task gets here, the DISCOVER `email` rung writes a request draft (`email.request`) only when `discovery.email_rung_enabled` is on and a contact is known; on dev every `email` rung logged for the groups of the 240 open dead ends reads `email-producer-disabled` (2026-09-11) |
| A card after unusual review sequences | A document rejected, then reopened and approved leaves its card open. A reviewer taking only the card's item off a document and approving the rest leaves it closed. With two files on one card, rejecting the one that closed it reopens the card even if the other is still in Review | Left out 2026-11-10: each needs more state on the card for a rare sequence, and the first and third leave a card visible, the safe side |
| Uploading a whole folder | `web/static/upload.js` refuses a dropped folder with a line on its row; it does not walk the folder | Left out 2026-11-09: a drop adds files one level deep, and a folder is the likeliest way to archive something by mistake, which cannot be undone |
| Sending email | Nothing anywhere sends | The system writes drafts; a person sends them and marks them `sent`. `email.send_policy` was meant to gate draft-vs-auto and is read by nothing |
| Unattended EUDAMED sweeps | `eudamed.sweep` never self-emits: `handle_eudamed_sweep` (`app/handlers/eudamed.py:730-874`) ends without an enqueue, `app/scheduler.py:435-442` says in its docstring that adding one there is the defect it exists to prevent, and the only enqueue site is the release button (`web/registry.py:1816`) | A human releases every run. Standing ruling, not an oversight |
| Rate limiting on the public names | **Webstore only, in memory** (`web/limits.py`, 2026-11-23): per customer IP on `/d/*` (30 distinct documents a minute, 100 a day), a 1,200/min ceiling per API key, a never-blocking alert at 200 distinct documents linked per key a day. Nothing limits `/item/*` (the BC link key) or staff | Counters live in the one `web` process and reset on every restart. The BC key is one shared static value inside URLs, so whoever sees one link can open any item card by number, as often as they like. A scraper using many addresses is slowed, not stopped (closing that needs Erpium to forward a customer id). Caddy's own limiter is a plugin, not in the stock `caddy:2.11.9` image. Followup `[bc-link-key-rate-limit]` |
| `reextract` in batch mode | `reextract.refusal()`, `app/reextract.py`, refuses whenever `batching.extract_mode()` is `batch`, dry run included | `batch_ref` is keyed `(content_hash, tier)` with no revision (`migrations/001_queue.sql`), so a resolved row hands the old results back and a re-read in batch would write them again as a new `extract_rev`. Lifting this needs a revision (or the read label) in that key. The check reads the environment of the process the command runs in, which is why the runbook runs it in `worker` |
| Cache tokens on the status board | The `extraction_spend` view (`migrations/010_extraction_cost.sql:41-52`) sums `input_tokens` only, shown as **Input tok** (`web/templates/status.html:260`) | Since prompt caching (2026-10-12, [extraction.md](extraction.md)) `input_tokens` is the uncached remainder, so the column falls once a read caches, Sonnet image reads first. **Cost (USD)** stays right: it is computed with the cache tokens, and every `extraction_cost` row keeps `cache_read_tokens` / `cache_creation_tokens`. Showing them needs a view migration |
| A date printed as an image in the page content | `pdf.annotation_image_pages` finds an image an ANNOTATION paints (VOCO's e-signature stamp); an image the page content itself places (a pasted signature or stamp holding a date) is not found, and a `text` or `sparse` page carrying one counts as read in full for the null rule | Nothing can tell from the file whether such an image holds a field without reading it, and logos and signatures are everywhere: 904 of the mirror's 1,057 text documents place an image on a `text` or `sparse` page (2026-10-13), so counting them would send nearly every text document to an image read. The annotation case is narrow (95 of 1,341 mirror PDFs, 2026-10-13) and is where the Task 8 loss was ([extraction.md](extraction.md)) |
| Future issue date on a whole-range document | `handle_validate_doc`, the manufacturer-binding route returns before the date checks | A misread future date on a whole-range document raises no `date-insane`. The currency view still treats it as undated, so it cannot outrank a real date. Pinned by `test_a_future_issue_date_is_not_checked_on_the_whole_range_route` |

## Built but not wired

| Thing | State |
|---|---|
| `fetch.robots_ttl_hours` | `app/robots.py::check` is wired since 2026-09-03 — called from the crawl rung (`app/handlers/discover.py:491`) and the probe (`app/handlers/playbook_probe.py:136`) — and neither of those passes `ttl_hours`, so for them the cache uses `robots.py`'s own 24-hour default. Since 2026-09-11 `fetch.url` consults it too and does pass the key (`app/handlers/fetch.py`), so the key now configures FETCH's reads and nothing else; the `refused_host` list remains the operator ruling that survives a permissive robots.txt |
| Five scheduler features | Default off: the email discovery rung, expiry emails, failure re-onboarding, mailbox polling (switched on in production since 2026-10-06), the EUDAMED certificate register. See [config-reference.md](config-reference.md#scheduler) |
| An image read's page list in batch mode | The text ladder's image reads render the pages that point at the open fields (`tiers._image_pages`: T1's cites, the field's label, a mixed PDF's scanned pages and the pages where an annotation paints an image; plan Task 4), but an explicit page list works on the sync path only: `AnthropicBatchClient.build_requests` refuses one, because `batch_ref` does not store the pages sent and the cited image index could not be translated back on a later poll. So in batch mode the page choice is dropped and the image reads see pages 1-4, as before Task 4; on the eval that loses one field's page (a certificate cited on page 26). Delete this row when `batch_ref` keeps the page list |

## Looks configurable, is not

Five config keys have no effect (counted 2026-10-12, after the scan ladder
wired `extract.image_settle`, `gate.agreement_min`, `models.vision_first` and
`models.second_read`): four never read (`email.send_policy`,
`mfr_binding.auto_link`, `mfr_binding.per_manufacturer`,
`scheduler.failure_monitor_interval_hours`), and `queue.max_attempts`,
shadowed. Full detail and the
failure modes in [config-reference.md](config-reference.md#keys-that-do-nothing).

The one worth repeating here: **`queue.max_attempts` is shadowed.**
`queue.enqueue` declares `max_attempts=5`, the same default, and no caller
passes the config value in, so setting `QUEUE_MAX_ATTEMPTS` changes nothing. It
has never produced a visible bug because the numbers happen to match; it would
surface during an incident, which is the worst time to discover it. The other
three `queue.*` keys reach the queue since 2026-09-04 (`run_forever` passes
`cfg.queue` to `run_once`, `app/workers/runner.py`).

**Alerting reaches exactly one place.** `app/alerts.py` POSTs to
`alerts.webhook_url` when a job dead-letters, and nothing else calls it. There is
no alert for a worker that died, a stalled queue, or a cron that stopped firing —
those are still visible only by opening the UI. Added 2026-09-04; before that
nothing in `app/` or `web/` could reach a human at all.

**The spend caps are not caps.** `budget.sweep_cap_eur` (€100) and
`budget.monthly_cap_eur` (€40) are referenced only by the status board's display
dict at `web/app.py:1637,1639`. Nothing in `app/` stops, throttles or defers work
when spend passes either. Followup `[budget-caps-not-enforced]`.

## Enforced in code, not in the database

Assume the schema guarantees these and you will write a broken migration or a
broken repair script.

| Rule | Where it actually lives |
|---|---|
| **C6 chain-pointer identity** — `superseded_by` only joins documents of identical `(type, regulation)` | The GATE handler only (`_assert_chain_identity`, the fast path being the one writer left). `migrations/005_registry.sql:12,39` says so explicitly: it compares two rows and "cannot be expressed as a row CHECK". No trigger was added |
| **Invariant 5** — which document is current per item and type | The view `item_document_history` / `item_document_production` (migration 071), computed on every read; nothing stores it. A reader that selects on `document.status` instead of the view or `app/currency.py` reintroduces the old document-wide rule |
| **Invariant 2** — complete evidence on every production value | `_require_complete_evidence`, `app/handlers/gate.py:237`. The always-required columns are `NOT NULL`, which is the only database-level part |
| **The T1/T2-only page rule** | `evidence.page` is a plain nullable `int` (`migrations/005_registry.sql:70`) with no CHECK. The T0/T3-pageless carve-out is handler logic at `app/handlers/gate.py:262` |
| **The `match_basis` vocabulary** | Documented in comments only. The database enforces just the production cap — `item_document_trusted_basis_ck`, rewritten by migration 021 — not the list of legal values |
| **`data_anomaly.kind`** | Closed vocabulary in `app/results.py`; no DB CHECK |

Invariant 1 is the exception that *is* enforced structurally: `migrations/007_roles_grants.sql` never grants the web role write access to `document`, `item_document`, `evidence` or `audit_log`. Two ruled exceptions exist and neither is a queue handler — see [handlers.md](handlers.md#invariant-1-and-its-two-ruled-exceptions).

## Choices that are not going to change

Listed so nobody re-opens them without reading the reasoning first.

| Choice | Why | Where the reasoning lives |
|---|---|---|
| Sync, no asyncio | The workload is polite-rate fetch plus batched LLM plus cheap logic. Async buys nothing and costs debuggability | CLAUDE.md |
| Raw SQL, no ORM | — | CLAUDE.md |
| Hand-rolled queue, ~150 lines | `pgqueuer` is the documented escape hatch. Do not add it preemptively | `app/queue.py`, [dentalia-v3-v4-system-design.md](../dentalia-v3-v4-system-design.md) |
| `pg_trgm` then `rapidfuzz` | `splink` is the upgrade path, not now | CLAUDE.md |
| No Node, no build step in the UI | Fonts and assets are vendored under `web/static` | `web/static/css/style.css:1-4` |
| One Business Central, one catalogue | There is no separate Zagreb system. The five columns holding the tag are single-valued; do not reintroduce a choice over them | CLAUDE.md |
| `coverage_scope` has two values | `item` was retired 2026-08-12 and is unreachable on three levels | `migrations/022_coverage_scope_vocabulary.sql` |
| The Review panel's PDF is the browser's own viewer | No server-side rendering or thumbnail: the panel is an `<iframe>` of `/documents/{id}/file`, and `Dockerfile.web` stays slim with no PyMuPDF. The file route's year-long private cache is what makes reopening a row cheap | Office UI redesign spec § 6; `document_file` in `web/app.py`; the header of `Dockerfile.web` |

## Known drift in the UI

Not limits of the system, but things a developer should know are wrong before a
client asks. All logged in `tasks/followups.md`.

| What | Followup |
|---|---|
| Screens print internal vocabulary at the user — one button is literally labelled *"Enqueue ingest.run"* | `[ui-wording]` |
| Four screens instruct the reader to run shell commands they cannot run | `[shell-commands-on-client-screens]` |

## S2.2 — the onboarding wizard is half built (2026-09-03)

| What is missing | Where |
|---|---|
| ~~**No front door.**~~ **WRONG, corrected 2026-09-04.** `registry.start_playbook` + `POST /manufacturers/{name}/playbook` + the *Start a playbook* card on `manufacturer_detail.html` already create a playbook from the browser, and `tests/test_playbook_start.py` covers it. Measured: all **384** canonical manufacturers have a `manufacturer` row and all **346** without a playbook are startable in the browser today — the seed derives the row from `vendor_master`, so the CLI is not in this path. The spec's §5/§7 q4 wording predates that route and was carried in here unverified. The route through landed the same day: `web/onboarding.py`, `/onboarding`, four steps plus three recorded exits | `web/registry.py::start_playbook`, `web/onboarding.py` |
| **No suggestion engine.** The wizard does not propose candidate library URLs; an operator pastes one | spec §5 |
| **No authenticated portals.** Euronda's library is registration-gated; a probe behind a login is a manual task | crawl design §5 |
| **`pagination` cannot be authored from the browser.** The probe form writes `index_url`, `link_pattern`, `allow_hosts`, `max_links` and `doc_type_from`, and pins `same_host_only` True. A save PRESERVES `pagination` on a recipe that already has one (matched by `index_url`), so editing a paginated recipe through the UI does not silently break it — but creating one still needs the JSON file and `manufacturers seed`. `allow_hosts` came onto the form 2026-09-07: an empty box is unambiguous where an unticked `same_host_only` checkbox would not be, and Ultradent (library on `ultradent.com`, all 147 PDFs on `assets.ctfassets.net`) could not otherwise be authored at all | `crawl_from_form`, `web/registry.py` |
| **No suggestion engine.** Nothing proposes a candidate library URL; the operator pastes one. Step 3 of the approved mockup, deliberately out of the MVP | spec §5 |
| **The failure-monitor reonboard path is unbuilt.** `playbook.reonboard` serves the UI probe only; a scheduler-enqueued reonboard job raises rather than reporting success | `handlers.md` |

## Related

- [config-reference.md](config-reference.md) — the full key-by-key picture
- [handlers.md](handlers.md) — per-tag behaviour, including what dead-letters
- [PHASES.md](../../PHASES.md) — the live gap register; gaps get closed there, not here
- [dentalia-mdr-pipeline-ground-truth.md](../dentalia-mdr-pipeline-ground-truth.md) — options considered and rejected

## Business Central — the manufacturer read has no route or schedule (2026-10-05)

Writes to BC are live since 2026-10-06 (`BC_WRITE_ENABLED=true`, first write on
605275); the daily drift re-push is on since 2026-12-08. What is still missing:

| What is missing | Where |
|---|---|
| **`allmanufacturers` has no browser route and no schedule.** The profile was corrected to the live shape (`code`, `name`, `systemId`; measured 2026-10-05) and `vendor-master --from-bc` reads it from the CLI. The `/import` manufacturer card still takes a file only, and nothing runs it weekly ([spec](../superpowers/specs/2026-10-05-bc-weekly-sync-design.md)) | `app/cli.py::cmd_vendor_master`, `web/templates/import.html` |

## Alerting — the last mile cannot be closed from inside (2026-09-07)

`app/health.py` and the `health-watch` cron now push a line off the machine when
a service stops beating, the queue stops moving, or a cron's perpetual tick dies.
One line per condition, a recovery line when it clears, suppression in
`alert_state`.

| What is still missing | Why it cannot be fixed here |
|---|---|
| **Nothing reports that the queue itself is dead.** The checks run as a cron ON the queue, so if every worker is gone, nothing evaluates them and the silence is indistinguishable from health | A process cannot report its own absence. This needs an external dead-man's switch — something that alerts when our ping *stops* arriving (healthchecks.io and similar; ntfy has no such feature). That is a new external account and a decision for Denis |
| **A wedged worker that still beats but never claims** is caught only by the stall check, and only once it has claimed at least one job in this database's life | `service_heartbeat` is written before each unit of work, so beating proves the loop turns, not that work moves. The stall check is the cover, and it deliberately treats a never-started queue as "not an incident" rather than alerting on every fresh install |
