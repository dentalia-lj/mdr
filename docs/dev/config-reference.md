# Config reference

**Status:** live. Every default, env var and TOML path below was extracted
mechanically from `app/config.py` on 2026-08-31, not transcribed by hand. The
"read by nothing" section was verified by searching all of `app/`, `web/` and
`tools/`.

`app/config.py` is the source of truth. This file exists because nothing else
reproduces it in one place, and because a handful of keys do not do what their
name implies.

## How a value is chosen

Env var **over** TOML overlay **over** the dataclass default. `load_config()`
composes it once; the result is frozen.

The TOML overlay is optional and named by **`DENTALIA_CONFIG_TOML`**. If that
variable is unset there is no overlay. If it is set and the file is missing or
broken, that is a hard error — a silently ignored config file is a footgun.

Defaults live on the dataclass fields and are deliberately never repeated inside
`load_config()`. The one time they were duplicated, the copy shipped a 90-day
renewal horizon against a 30-day ruling and left `storage` defaulting to an
adapter that raises.

## Read this before changing anything

### Keys that change what reaches production

| Key | Why it is dangerous |
|---|---|
| `gate.high` | One number gates four separate decisions, including whether a document is published without a human. Lowering it widens auto-publish |
| `validate.min_unscoped_ref_len` | Lowering it re-admits ambiguous short product references. 85 catalogue REFs are 1–3 characters |
| `resolve.name_suggest` | Equal to `name_accept` on purpose. Restoring a gap between them previously left 36.5% of the catalogue ungrouped, and an ungrouped item can hold no documents |
| `web.require_authenticated_user` | `False` means `gate.apply`'s `decided_by` comes from an untrusted form field instead of the proxy-verified header. Compose sets it `True`; dev and tests default `False` |
| `web.api_database_url` | Must stay the non-owner `dentalia_api` role. Pointing the UI at the owner role lets it write the registry directly, defeating invariant 1 |
| `discovery.hold` | A global kill switch on all new discovery. Easy to set for a cold start and forget |
| `ingest.process_md_unknown` | `False` silently drops rows with a blank device class — possibly medical devices — out of the pipeline |
| `email.zip_*` | Zip-bomb guards. Raising any of them re-opens a measured 42 KB → 4.5 GB expansion |
| `models.t1` / `models.t2` | A tier swap requires the Phase 0 diff protocol to be re-run |
| `models.vision_first` / `models.second_read` | Same rule. Every scan is read by them since 2026-10-12 (the scan ladder, plan Task 3), and every text document T1 leaves a field open on reads `vision_first` (plan Task 4) |
| `adapters.storage` | `"gdrive"` makes every archive write raise until gap G7 lands |
| `storage.local_root` | A relative path means archived files are lost on container restart |
| `budget.*` | **Displayed, never enforced.** `sweep_cap_eur` and `monthly_cap_eur` appear only in the status board's display dict. No code in `app/` stops or throttles anything when spend passes either. They read like safety valves and are labels |
| `connection.anthropic_api_key` | Empty hard-fails worker startup, on purpose, since 2026-08-12 |
| `web.playbooks_dir` | A test seam. Setting it in production reads and saves against a second, staler copy instead of the database |

### Keys that cannot be set on a deployed stack

Separate from the two kinds below, and invisible to any grep of `app/`: a key
can be read by live code and still be unreachable in a container. **Compose
passes no `.env` into any service** — it reads that file for `${}` interpolation
only, and there is no `env_file:` anywhere — so a key has to be named in a
service's `environment:` block to exist inside the process.

Measured 2026-09-14 by reading the running containers: of the 107 keys
`app/config.py` consumes, **60 reach neither `worker` nor `web`** and therefore
run on code defaults, `.env` notwithstanding. `DENTALIA_CONFIG_TOML` is among
them, so the TOML overlay described above is dead in a container too — the code
default is the only reachable value.

No value is currently *wrong*: injecting every documented value into a config
load inside the worker changed exactly one setting, and `.env.example` was the
incorrect side (`RESOLVE_NAME_SUGGEST`, fixed the same day).

Full list, the placement rule, and the implementation traps:
[`2026-09-14-config-placement-design.md`](../superpowers/specs/2026-09-14-config-placement-design.md).
**Deferred by Denis 2026-09-14.** Read it before adding any key to compose.

### Keys that do nothing

Two kinds. The second kind is the dangerous one. (`extract.image_settle`,
`gate.agreement_min`, `models.vision_first` and `models.second_read` were
listed here until the scan ladder wired them, 2026-10-12.)

**Never referenced anywhere.** The identifier does not appear in `app/`, `web/`
or `tools/` at all (outside `app/config.py`, which loads it).

| Key | Env var | Note |
|---|---|---|
| `email.send_policy` | *(TOML only)* | Intended to gate draft-versus-auto sending. The system never sends email at all, so nothing consults it |
| `mfr_binding.auto_link` | *(TOML only)* | — |
| `mfr_binding.per_manufacturer` | *(TOML only)* | — |
| `fetch.robots_ttl_hours` | `FETCH_ROBOTS_TTL_HOURS` | read by `fetch.url` only (since 2026-09-11): how long a host's robots.txt answer is reused before FETCH asks again. The crawl rung and the probe (`discover.py`, `playbook_probe.py`) still pass nothing and get the module's own `24`. Blast radius: longer means a host that tightens its robots.txt is obeyed later; a transport failure is cached 5 minutes regardless |
| `scheduler.failure_monitor_interval_hours` | `SCHEDULER_FAILURE_MONITOR_INTERVAL_HOURS` | The tick runs daily regardless |

**Shadowed by an identical function default.** The name exists in the code, so a
casual grep looks reassuring — but the config value never reaches it.

| Key | Env var | What actually applies |
|---|---|---|
| `queue.max_attempts` | `QUEUE_MAX_ATTEMPTS` | `queue.enqueue`'s own `max_attempts=5` |

No caller passes `cfg.queue` into `queue.enqueue`, so setting `QUEUE_MAX_ATTEMPTS`
still changes nothing. The defaults happen to be identical, which is why this has
never produced a visible bug.

**The other three were on this list until 2026-09-04 and are not any more.**
`queue.visibility_timeout_s`, `queue.backoff_base_s` and `queue.backoff_cap_s`
now reach the queue: `run_once` takes `queue_cfg` and threads it into
`queue.claim` and `queue.fail`, and `run_forever` passes `cfg.queue`
(`app/workers/runner.py:57-68,101`). This one mattered — the config default was
raised 300 -> 1800 on 2026-09-02 to stop a 38-page `eudamed.sweep` being
reclaimed mid-transaction, and for two days the running worker kept reclaiming at
300 because the value never left the config object.

`models.rank` was on that list until 2026-09-02 and no longer is: the live T1
candidate ranker is wired (`app/extract/ranking.py`), and `_default_rank` reads
this key to build its client. Blast radius: it selects the model DISCOVER pays
to score search candidates, at roughly $0.004 per group on the Haiku default.
Point it at a more expensive tier and every search-path group costs
proportionally more, with no other behaviour change — the fetch/no-fetch
decision stays `discovery.rank_threshold`, a rule the model never sees.

## Every key

Defaults are the dataclass values. Every row's TOML path is the section and field
name shown, unless noted.

### `gate` — GATE thresholds

| Key | Type | Default | Env var |
|---|---|---|---|
| `gate.high` | float | `0.92` | `GATE_THRESHOLD_HIGH` |
| `gate.med` | float | `0.75` | `GATE_THRESHOLD_MED` |
| `gate.agreement_min` | float | `0.70` | `GATE_AGREEMENT_MIN` |

TOML paths are `gate.threshold_high` / `gate.threshold_med` — the only section
whose TOML names differ from its field names. `gate.agreement_min` is
`gate.agreement_min` in TOML too.

`agreement_min` (rulings of 2026-10-12) is the confidence each of two agreeing
reads must state before their agreement counts: for GATE's combined score
`1 - (1 - c1)(1 - c2)`, and for a scan field settled by two cheap image reads.
It sits under `gate` because PRD v3 § 11 names it `gate.agreement_min` and GATE
is where the combined number is used; the plan's Task 1 had put it under
`extract`. Read since 2026-10-12 by three places. The scan ladder (`tiers.
run_scan_ladder`, `checks.agree`): two cheap image reads of a scan that give
one well-formed value, each at least this sure, settle the field without
Sonnet. The text ladder settles on T1 and the cheap image read agreeing at any
confidence (ruling 4, "as measured, no per-read minimum"); both ladders read
the key since 2026-10-13 (plan Task 5b) only to decide whether a gate field's
agreement already counts at GATE, which spares it the confirming read, and
whether the stored read reaches it at all, without which no agreement can
count (`tiers._to_confirm`: `T1-second`, or the gate fields in `T2-second`). GATE
(`gate._confidences`, extraction-ladder plan Task 5): a
required field two reads agreed on counts `1 - (1 - c1)(1 - c2)` in the score
only when both calibrated numbers are at least this, and `evidence.confidence`
stores the raw combination when it counted. The confidence note under both
evidence tables and on `/api-reference` quotes this value, read at web
start-up. Blast radius:
lower lets two weak cheap reads settle a scan field Sonnet would have read,
and lets two weak reads combine past `gate.high` and publish a document and
its trusted links without a person (0.6 + 0.85 combines to 0.94, the case the
floor was set to keep out); higher sends more scan fields to Sonnet and holds
more agreed documents at `staged`, and changes which gate fields get the
confirming read: more where an existing agreement now falls under it, fewer
where the stored read itself does (no agreement could count then).
GATE's half acts on fields whose evidence names an agreeing read, which both
ladders stamp since 2026-10-13 (plan Task 5b). It never moves the manufacturer
auto-bind, the manufacturer-name check or the supersede fast path: those read
the stored read's own number.

Not to be confused with the extraction escalation threshold, which is a hardcoded
`0.95` parameter of `tiers.run_extraction` and is not config at all.

### `resolve` — grouping

| Key | Type | Default | Env var |
|---|---|---|---|
| `resolve.name_accept` | float | `0.90` | `RESOLVE_NAME_ACCEPT` |
| `resolve.name_suggest` | float | `0.90` | `RESOLVE_NAME_SUGGEST` |
| `resolve.name_candidate_k` | int | `20` | `RESOLVE_NAME_CANDIDATE_K` |

### `discover` — the discovery ladder

| Key | Type | Default | Env var |
|---|---|---|---|
| `discovery.topk` | int | `3` | `DISCOVER_TOPK` |
| `discovery.rank_threshold` | float | `0.60` | `DISCOVER_RANK_THRESHOLD` |
| `discovery.recency_days` | int | `30` | `DISCOVER_RECENCY_DAYS` |
| `discovery.max_search_candidates` | int | `10` | `DISCOVER_MAX_SEARCH_CANDIDATES` |
| `discovery.crawl_rank_max` | int | `1500` | `DISCOVER_CRAWL_RANK_MAX` |
| `discovery.crawl_rank_floor` | int | `5` | `DISCOVER_CRAWL_RANK_FLOOR` |
| `discovery.email_rung_enabled` | bool | `False` | `DISCOVER_EMAIL_RUNG_ENABLED` |
| `discovery.manufacturer_button_cap` | int | `25` | `DISCOVER_MANUFACTURER_BUTTON_CAP` |
| `discovery.hold` | bool | `False` | `DISCOVER_HOLD` |
| `discovery.default_source_priority` | list | `recency, known_url, playbook, eudamed, search, email, manual` | *TOML only* |

### `adapters` — which implementation loads

| Key | Type | Default | Env var |
|---|---|---|---|
| `adapters.source` | str | `csv` | `SOURCE_ADAPTER` |
| `adapters.storage` | str | `local` | `STORAGE_ADAPTER` |
| `adapters.search` | str | `brave` | `SEARCH_ADAPTER` |
| `adapters.email` | str | `imap` | `EMAIL_ADAPTER` |

### `storage`

| Key | Type | Default | Env var |
|---|---|---|---|
| `storage.local_root` | str | `./archive` | `STORAGE_LOCAL_ROOT` |
| `storage.base_url` | str | `""` | `STORAGE_BASE_URL` |
| `storage.gdrive_folder_id` | str | `""` | `STORAGE_GDRIVE_FOLDER_ID` |

### `models`

| Key | Type | Default | Env var |
|---|---|---|---|
| `models.t1` | str | `claude-haiku-5-5` | `MODELS_T1` |
| `models.t2` | str | `claude-sonnet-5-5` | `MODELS_T2` |
| `models.rank` | str | `claude-haiku-4-5` | `MODELS_RANK` |
| `models.email_summary` | str | `claude-haiku-4-5` | `MODELS_EMAIL_SUMMARY` |
| `models.vision_first` | str | `claude-haiku-5-5` | `MODELS_VISION_FIRST` |
| `models.second_read` | str | `claude-haiku-5-5` | `MODELS_SECOND_READ` |
| `models.suggest` | str | `claude-haiku-5-5` | `MODELS_SUGGEST` |

`email_summary` is its own key so a tier swap cannot drag it along with `rank`.
Invariant 12 caps it at the cheap tier. Both stay on `claude-haiku-4-5` after the
extraction ladder; moving them is a follow-up with its own measurement
(`tasks/followups.md` `[rank-email-summary-haiku-5-5]`).

`t1` moved from `claude-haiku-4-5` to `claude-haiku-5-5` on 2026-10-12
(extraction-ladder ruling 1, plan Task 4), the dataclass default and the
loader's fallback both (`tests/test_config.py` guards the pair). It serves the
T1 read and the text doc-class call (`doc-class`, sent with thinking off since
then: Haiku 5.5 thinks by default and the call answers in 256 tokens). Blast
radius: every text document T0 does not settle; Haiku 5.5 costs a tenth of
Haiku 4.5 per token ($0.10 / $0.50 against $1 / $5 per MTok) but thinks by
default, so its output tokens per call are higher. Rollback (Denis,
2026-10-13): no `MODELS_*` key is added on the server, and going back means
redeploying the previous commit, not pointing `models.t1` at
`claude-haiku-4-5` under the new ladder, because the ladder's settle and
agreement thresholds were measured on Haiku 5.5 (plan commit 74d5814). The
eval of 2026-10-08 also measured Haiku 4.5 lower (87% against 90% of 130
labelled fields).

`vision_first` and `second_read` (2026-10-12) name the models of the extraction
ladder's newer read steps, `app/extract/llm.py` `READ_STEPS`: `vision_first`
serves `T2-first` (the cheap image read before Sonnet) and `doc-class-image`
(the scan doc-class call); `second_read` serves `T1-second` and `T2-second`,
both sent with thinking off. Since 2026-10-12 the scan ladder sends
`doc-class-image`, `T2-first` and `T2-second`, and the text ladder (plan Task 4)
`T2-first` for what T1 leaves unproven. Since 2026-10-13 (plan Task 5b) the
text ladder also sends `T1-second`, on the whole text, for the gate fields
(`type`, `regulation`, `coverage_scope`) nothing proves or confirms, and the
scan ladder's `T2-second` carries those fields too, so it is sent even when the
first read settled everything else. Blast radius: every scan and every text
document T1 does not settle (31 of 79 on the eval) takes a `vision_first` read,
so pointing it at a Sonnet-class model multiplies the image-read bill roughly
twentyfold (Haiku 5.5 $0.10 / $0.50 per MTok against Sonnet 5.5's $2 / $10);
`second_read` reads 35 of 79 text documents a second time (a whole-text read)
and every scan, and decides the agreement GATE combines into the gate fields'
score, so a model swap there needs the eval re-run.

`suggest` (2026-12-09) names the model of Suggest items on Review: one direct
call per button press (not the Batch API), reading the PDF's first pages and the
shortlist (`app/suggest_items.py`; `docs/decisions.md`, 2026-12-09). Its own
key so a tier swap elsewhere does not move it unseen. Blast radius: changes what
Suggest items reads and costs; nothing else. The spike measured about $0.03 for
16 documents on Haiku 5.5; a Sonnet-class model costs roughly twenty times that.

None of the `models.*` keys is in any compose service's `environment:` block,
so on a deployed stack every one of them runs on its code default (see "Keys
that cannot be set on a deployed stack").

### `extract`: the extraction ladder

| Key | Type | Default | Env var |
|---|---|---|---|
| `extract.image_settle` | float | `0.85` | `EXTRACT_IMAGE_SETTLE` |

On a scan, a field the cheap image read (`T2-first`) states at or above this
confidence is settled and goes no further. 0.85 is the measured setting
(`tools/ladder_probe.py`). Read by the scan ladder (`tiers.run_scan_ladder`,
2026-10-12) and, since 2026-10-13 (Denis's ruling), by the text ladder for one
case only (`tiers._image_only`): a value the cheap image read cites on a page no
text read sees in full, a scanned page of a mixed PDF or a page where an
annotation paints an image (VOCO's e-signature stamp, which alone prints the
issue date). Every other value a text document's image read gives settles by
the evidence checks, a check-valid Basic UDI-DI or agreement with T1, never by
its confidence; a Basic UDI-DI the text labels never settles by it. The
extract handler passes it on every extraction, sync and batch. The value must
also be well-formed (`checks.well_formed`: an ISO date, a type, scope or
regulation from its vocabulary, a certificate that is not a notified-body
number) whatever the confidence. Blast radius: lower lets a less certain cheap
read stand on a scan and on those pages of a text document; higher sends more
of them to the second read (scans) and to Sonnet (both). On the SFTP mirror
(2026-10-13) 148 of the 1,057 text documents carry such a page: 53 a scanned
page, 95 an annotation's image (90 of them VOCO e-signed declarations). `EXTRACT_MODE` is a
different thing: a compose variable that becomes `DENTALIA_EXTRACT_MODE`, the
sync / batch transport switch, and is not part of this section.

### `batch` and `fetch`

| Key | Type | Default | Env var |
|---|---|---|---|
| `batch.poll_interval_s` | int | `900` | `BATCH_POLL_INTERVAL_S`. On `worker` since 2026-09-28; before that it was unsettable. How long a batch-mode `extract.doc` waits between status checks: a document escalating to T2 waits two of these on top of Anthropic's own time. Batch is the wrong mode for a backfill (deployment.md § 6.6, measured 2026-09-28): use `EXTRACT_MODE=sync` |
| `fetch.politeness_ms` | int | `2000` | `FETCH_POLITENESS_MS` |
| `fetch.recency_window_days` | int | `21` | `FETCH_RECENCY_WINDOW_DAYS` |
| `fetch.robots_ttl_hours` | int | `24` | `FETCH_ROBOTS_TTL_HOURS` |

### `budget`

| Key | Type | Default | Env var |
|---|---|---|---|
| `budget.sweep_cap_eur` | float | `100.0` | `BUDGET_SWEEP_CAP_EUR` |
| `budget.monthly_cap_eur` | float | `40.0` | `BUDGET_MONTHLY_CAP_EUR` |
| `budget.eur_per_usd` | float | `0.92` | `BUDGET_EUR_PER_USD` |

`eur_per_usd` is a manual rate, not a live one. A stale value misreports EUR
spend on the status board.

### `renewal`

| Key | Type | Default | Env var |
|---|---|---|---|
| `renewal.horizon_days` | tuple | `(30,)` | *TOML only* |
| `renewal.request_cadence_days` | int | `7` | `RENEWAL_REQUEST_CADENCE_DAYS` |
| `renewal.reminder_after_days` | int | `14` | `RENEWAL_REMINDER_AFTER_DAYS` |
| `renewal.escalate_after_reminders` | int | `3` | `RENEWAL_ESCALATE_AFTER_REMINDERS` |

`horizon_days` must stay equal to `compliance.EXPIRY_HORIZON_DAYS`. A test
guards it: the manufacturer card would otherwise call a document fine on a day
the scheduler is already chasing it.

### `email`

| Key | Type | Default | Env var |
|---|---|---|---|
| `email.send_policy` | str | `draft` | *TOML only* — **read by nothing** |
| `email.imap_host` | str | `""` | `IMAP_HOST` |
| `email.imap_port` | int | `993` | `IMAP_PORT` |
| `email.imap_ssl` | bool | `True` | `IMAP_SSL` |
| `email.imap_folder` | str | `INBOX` | `IMAP_FOLDER` |
| `email.poll_since` | str | `""` | `EMAIL_POLL_SINCE` — ISO date, the first day of mail the poll reads (IMAP `SINCE`, the server's arrival date, the day itself included). **Required once the mailbox is configured**: empty or malformed with credentials set raises `ValueError`, so the poll dead-letters and alerts rather than reading the mailbox's whole history. **Blast radius:** moving it later re-reads nothing already in `email_poll_log` (the ledger filter runs first), but moving it EARLIER pulls every older message in, each with a summary call and its attachments archived and extracted. Set it once, to the day of the first production deploy (Denis, 2026-09-24) |
| `email.poll_max_messages` | int | `200` | `EMAIL_POLL_MAX_MESSAGES` — messages taken per poll. **Pacing, not a limit** since 2026-09-24: the ledger filter runs before the cap, so new mail past it waits for the next poll and is counted as `deferred_to_next_poll`, never lost. It bounds one job's work, which keeps a poll well inside the 30-minute visibility timeout |
| `email.zip_expand` | bool | `True` | `EMAIL_ZIP_EXPAND` |
| `email.zip_max_members` | int | `50` | `EMAIL_ZIP_MAX_MEMBERS` |
| `email.zip_max_member_mb` | int | `25` | `EMAIL_ZIP_MAX_MEMBER_MB` |
| `email.zip_max_total_mb` | int | `100` | `EMAIL_ZIP_MAX_TOTAL_MB` |
| `email.zip_max_ratio` | int | `200` | `EMAIL_ZIP_MAX_RATIO` |
| `email.summary_enabled` | bool | `True` | `EMAIL_SUMMARY_ENABLED` |
| `email.summary_min_chars` | int | `0` | `EMAIL_SUMMARY_MIN_CHARS` |
| `email.summary_max_chars` | int | `6000` | `EMAIL_SUMMARY_MAX_CHARS` |
| `email.summary_max_tokens` | int | `200` | `EMAIL_SUMMARY_MAX_TOKENS` |

### `mfr_binding`, `ingest`, `validate`

| Key | Type | Default | Env var |
|---|---|---|---|
| `mfr_binding.auto_link` | bool | `True` | *TOML only* — **read by nothing** |
| `mfr_binding.per_manufacturer` | dict | `{}` | *TOML only* — **read by nothing** |
| `ingest.process_md_unknown` | bool | `True` | `INGEST_PROCESS_MD_UNKNOWN` |
| `ingest.mfr_ref_source_by_code` | dict | `{}` | *TOML only* |
| `validate.min_unscoped_ref_len` | int | `6` | `VALIDATE_MIN_UNSCOPED_REF_LEN` |

`mfr_ref_source_by_code` overrides which physical column supplies `mfr_ref` per
BC code, and so feeds the invariant-3 REF identity.

### `queue` — three of four reach the queue

| Key | Type | Default | Env var |
|---|---|---|---|
| `queue.visibility_timeout_s` | int | `1800` | `QUEUE_VISIBILITY_TIMEOUT_S` |
| `queue.backoff_base_s` | int | `5` | `QUEUE_BACKOFF_BASE_S` |
| `queue.backoff_cap_s` | int | `3600` | `QUEUE_BACKOFF_CAP_S` |
| `queue.max_attempts` | int | `5` | `QUEUE_MAX_ATTEMPTS` |

`visibility_timeout_s`, `backoff_base_s` and `backoff_cap_s` are live since
2026-09-04. `max_attempts` is still shadowed by `queue.enqueue`'s own default —
see ["shadowed by an identical function default"](#keys-that-do-nothing) above.

### `alerts` — the only push notification in the system

| Key | Type | Default | Env var |
|---|---|---|---|
| `alerts.webhook_url` | str | `""` | `ALERTS_WEBHOOK_URL` |

Empty means alerting is off, and that is the right default everywhere except the
one machine that runs this for real — tests, CI and a developer laptop must not
post anywhere. Added 2026-09-04, when a measurement found zero hits for slack,
webhook, pagerduty, ntfy, telegram or any SMTP client across the tree: a job that
dead-lettered on a Friday evening sat unseen until somebody opened `/dead`.

**Blast radius.** One POST per dead-lettered job, from `app/workers/runner.py`
after the failure transaction commits. Nothing else calls it yet. `app/alerts.py`
swallows every failure and returns a bool, so an unreachable endpoint costs a log
line and up to 5 seconds on a path that was already failing.

**Shape.** A generic POST: the body is the message, `Title` and `Priority` ride in
headers. That is ntfy's contract. Slack and Discord read JSON and would need a
second shape behind the same function — never at the call sites.

**The URL is the whole credential**, so treat it like one. An ntfy topic is
readable AND writable by anyone who knows its name, and names are enumerable: a
short one leaks job failures and manufacturer names to whoever guesses it, and
lets a stranger post alerts that look like ours. Use a long random topic.

**Not the email feature.** `email.request` writes supplier drafts a person sends
by hand (ruling 2026-08-20). This is an operator alert to whoever runs the system.
Keep them apart: an alert must never become a channel for supplier mail.

### `connection` — secrets

| Key | Type | Default | Env var |
|---|---|---|---|
| `connection.database_url` | str | `postgresql://dentalia:dentalia@localhost:5432/dentalia` | `DATABASE_URL` |
| `connection.anthropic_api_key` | str | `""` | `ANTHROPIC_API_KEY` |
| `connection.brave_api_key` | str | `""` | `BRAVE_API_KEY` |
| `connection.serper_api_key` | str | `""` | `SERPER_API_KEY` |
| `connection.imap_user` | str | `""` | `IMAP_USER` |
| `connection.imap_password` | str | `""` | `IMAP_PASSWORD` |
| `connection.imap_login` | str | `""` | `IMAP_LOGIN` — the sign-in name when the server refuses the address; empty signs in as `IMAP_USER`. Dentalia's Exchange needs the domain account, `DOMAIN\user`, single-quoted in `.env` (verified 2026-10-05). **Never fold it into `IMAP_USER`**: `IMAP_USER` is part of `mailbox_id`, the `email_poll_log` key, so changing it makes every processed message look new, and its `@domain` is the own-domain guard in reply matching. Blast radius of a wrong value: every poll fails at sign-in, and on Exchange each failure counts toward the domain account's lockout policy, if it has one; that account is the BC account too |

### `web`

| Key | Type | Default | Env var |
|---|---|---|---|
| `web.host` | str | `127.0.0.1` | `WEB_HOST` |
| `web.port` | int | `8000` | `WEB_PORT` |
| `web.imports_dir` | str | `/imports` | `WEB_IMPORTS_DIR` |
| `web.upload_max_mb` | int | `25` | `UPLOAD_MAX_MB` |
| `web.api_database_url` | str | `postgresql://dentalia_api:dentalia_api@localhost:5432/dentalia` | `API_DATABASE_URL` |
| `web.require_authenticated_user` | bool | `False` | `WEB_REQUIRE_AUTHENTICATED_USER` |
| `web.trusted_user_header` | str | `X-Forwarded-User` | `WEB_TRUSTED_USER_HEADER` |
| `web.archive_root` | str | `./archive` | `WEB_ARCHIVE_ROOT` |
| `web.playbooks_dir` | str | `""` | `WEB_PLAYBOOKS_DIR` |
| `web.path_rewrites` | str | `""` | `WEB_PATH_REWRITES` |
| `web.api_keys` | str | `""` | `WEB_API_KEYS` |
| `web.bc_link_key` | str | `""` | `WEB_BC_LINK_KEY` |
| `web.public_base_url` | str | `""` | `WEB_PUBLIC_BASE_URL` |
| `web.download_link_secret` | str | `""` | `WEB_DOWNLOAD_LINK_SECRET` |
| `web.download_link_ttl_s` | int | `300` | `WEB_DOWNLOAD_LINK_TTL_S` |
| `web.rate_api_per_min` | int | `1200` | `WEB_RATE_API_PER_MIN` |
| `web.rate_downloads_per_ip_min` | int | `30` | `WEB_RATE_DOWNLOADS_PER_IP_MIN` |
| `web.rate_downloads_per_ip_day` | int | `100` | `WEB_RATE_DOWNLOADS_PER_IP_DAY` |
| `web.alert_docs_per_key_day` | int | `200` | `WEB_ALERT_DOCS_PER_KEY_DAY` |
| `web.operator_users` | tuple[str] | `()` | `WEB_OPERATOR_USERS` (comma-separated; whitespace stripped, empty entries dropped; a TOML array also works) |

Empty `api_keys` disables the service caller class entirely. It never means
"allow all". Empty `bc_link_key` makes `/item/*` return 404.

**The webstore keys** (2026-11-23 webshop API spec, `web/download_links.py`,
`web/limits.py`). Each needs a line under `web.environment` in
`docker-compose.yml`; `.env` alone does not reach the container.

- `download_link_secret` is a **secret** (top of `.env`). It signs the
  five-minute links `/api/documents/{id}/link` hands the webstore. **Empty
  switches webstore downloads off** (both routes 404); it never means
  "unsigned". Rotating it kills only the links issued in the last
  `download_link_ttl_s`.
- `download_link_ttl_s`: a link's lifetime. It only has to cover the redirect
  and a slow first byte, because the webstore asks for a fresh link on every
  click. Raised, a collected link lives longer; lowered below a minute, slow
  connections start getting 410.
- `rate_downloads_per_ip_min` / `rate_downloads_per_ip_day`: distinct
  documents one customer address may download (a repeat is free). **Set too
  low, real customers get 429**; a clinic behind one shared address counts as
  one customer.
- `rate_api_per_min`: per API key, every `/api/` call. Erpium has ONE key for
  all its customers, so **set too low, every webstore customer is refused at
  once**. It is a loop ceiling, not a quota.
- `alert_docs_per_key_day`: distinct documents linked under one key in a day
  before a WARNING and an amber status-board tile. **Never blocks.**
- All counters live in the `web` process and reset on a restart.

`operator_users` is the opposite way round, on purpose: **empty means every
login is an operator** (office UI redesign spec § 2), which keeps today's single
shared login working unchanged. A non-empty list is matched exactly,
case-sensitively, against the login in `trusted_user_header`, through
`web.access.is_operator`. Blast radius today, in two places:

- **The menu.** A login not in the list is not shown the collapsed **Operator**
  block at the bottom of the sidebar (System status, Failed tasks, Queues &
  health, Playbooks, Data quality, Decisions log, Scheduler, Business Central
  push, API). Hidden, not refused: every one of those pages still answers that
  login by URL (D3).
- **`/dead`.** A login not in the list loses the developer section's **Re-run
  all** and per-job **Re-run** buttons (D6); **Try the N again** and **Search
  again** stay for everyone, because Today posts to both and clearing a supplier
  timeout is the office's own work.
- **These writes are refused outright** (P5b 2026-09-15, widened by fix round 1
  the same day), with a 403 and the P7a error page reading *This action is for
  operators.*:

  | Route | Button |
  |---|---|
  | `POST /playbooks/{slug}` | Save on a playbook |
  | `POST /playbooks/{slug}/codes` | Claim a BC code |
  | `POST /playbooks/{slug}/revert` | Restore an earlier revision |
  | `POST /playbooks/{slug}/probe` | Look at a document library (enqueues a fetch) |
  | `POST /playbooks/{slug}/crawl` | Save the probed recipe |
  | `POST /onboarding/{name}/start` | Start a playbook from the guided flow |
  | `POST /onboarding/{slug}/domains` | Save the domains step |
  | `POST /onboarding/{name}/skip`, `/unskip` | Park a supplier, or bring it back |
  | `POST /bc-push/apply` | Send every difference to Business Central |
  | `POST /scheduler/run/{cron}` | Run now |
  | `POST /scheduler/arm/{cron}` | Arm |
  | `POST /dead/rerun-group` | Re-run every job behind one cause |
  | `POST /dead/{id}/rerun` | Re-run one dead job |
  | `POST /ingest` | The developer ingest form |

  `web/access.py::operator_guard` builds the dependency, `web/app.py` composes
  it with `_authenticated_user` and hands it to the modules that own those
  routes. It is a route dependency, so a refused request never reaches the
  handler and nothing is enqueued.

  **`web/onboarding.py` declares the guard itself**, and that is not
  belt-and-braces: it reaches `start_playbook` and `save_playbook_body` by
  IMPORTING them, not by posting to `/playbooks/{slug}`, so the guard on that
  route does nothing for the flow.

  **`/import` apply is deliberately not on the list.** It is the office's own
  work -- it is how the catalogue arrives -- and so is `POST /items/{ref}/
  bc-push`, which pushes one article a person is already looking at, and
  `/dead/retry-timeouts` and `/dead/search-again`.

Two cautions:

- It needs the proxy. With `require_authenticated_user` off there is no login,
  so a non-empty list makes **nobody** an operator.
- It is not a security boundary for PAGES, only for those six routes. D3 says
  so: an operator page typed as a URL still answers an office login.

### `scheduler`

| Key | Type | Default | Env var |
|---|---|---|---|
| `scheduler.tick_interval_s` | int | `300` | `SCHEDULER_TICK_INTERVAL_S` |
| `scheduler.ingest_watch_dir` | str | `""` | `SCHEDULER_INGEST_WATCH_DIR` |
| `scheduler.ingest_glob` | str | `*.xlsx` | `SCHEDULER_INGEST_GLOB` |
| `scheduler.ingest_catalogue` | str | `LJ` | `SCHEDULER_INGEST_CATALOGUE` |
| `scheduler.expiry_scan_interval_hours` | int | `24` | `SCHEDULER_EXPIRY_SCAN_INTERVAL_HOURS` |
| `scheduler.expiry_email_enabled` | bool | `False` | `SCHEDULER_EXPIRY_EMAIL_ENABLED` |
| `scheduler.expiry_rediscover_enabled` | bool | `False` | `SCHEDULER_EXPIRY_REDISCOVER_ENABLED` |
| `scheduler.expiry_rediscover_cap` | int | `25` | `SCHEDULER_EXPIRY_REDISCOVER_CAP` |
| `scheduler.coverage_scan_enabled` | bool | `False` | `SCHEDULER_COVERAGE_SCAN_ENABLED` |
| `scheduler.coverage_scan_cap` | int | `25` | `SCHEDULER_COVERAGE_SCAN_CAP` |
| `scheduler.report_dir` | str | `""` | `SCHEDULER_REPORT_DIR` — where `report.weekly` writes its HTML copy. Empty writes nothing, the same inert-until-configured shape `ingest_watch_dir` uses. Compose sets `/archive/reports`: inside the volume the worker already writes and `web` already mounts read-only, so a report survives a restart the way an archived document does. **Blast radius:** point it somewhere the worker cannot write and the weekly cron fails; point it somewhere `web` does not mount and `/reports` lists nothing while the files are being written fine |
| `web.reports_dir` | str | `""` | `WEB_REPORTS_DIR` — where `/reports` reads them from. Must name the same directory as `scheduler.report_dir` resolves to inside the web container. Empty makes the page say so rather than render an empty list that reads as "no reports exist" |
| `scheduler.failure_monitor_interval_hours` | int | `24` | `SCHEDULER_FAILURE_MONITOR_INTERVAL_HOURS` — **read by nothing** |
| `scheduler.failure_window_days` | int | `30` | `SCHEDULER_FAILURE_WINDOW_DAYS` |
| `scheduler.failure_miss_rate_threshold` | float | `0.5` | `SCHEDULER_FAILURE_MISS_RATE_THRESHOLD` |
| `scheduler.failure_min_sample` | int | `5` | `SCHEDULER_FAILURE_MIN_SAMPLE` |
| `scheduler.failure_reonboard_enabled` | bool | `False` | `SCHEDULER_FAILURE_REONBOARD_ENABLED` |
| `scheduler.email_poll_enabled` | bool | `False` | `SCHEDULER_EMAIL_POLL_ENABLED` |
| `scheduler.email_poll_interval_hours` | int | `6` | `SCHEDULER_EMAIL_POLL_INTERVAL_HOURS` |
| `scheduler.bc_ingest_enabled` | bool | `False` | `SCHEDULER_BC_INGEST_ENABLED` — the `ingest.bc-weekly` cron (polled every 6 h, fires once per ISO week, Monday from 00:00 UTC, recorded in `scheduler_run`); also needs `bc.base_url`. Enqueues the full BC catalogue read a person ran by hand from 2026-10-05 (`ingest.run`, `source: bc_odata`). **Blast radius:** that run upserts `item_mirror`, queues `resolve.group` per changed item, queues `bc.push` resets for every item whose BC link is another item's (a copied card: 1 on 2026-12-08; 200 a job; only *sent* while `bc.write_enabled`; an empty link is left alone), and alerts once on an unknown manufacturer code. Off by default (2026-12-09). Declared on `worker` and `web`: set it on both (`up -d worker web`) |
| `scheduler.bc_push_drift_enabled` | bool | `False` | `SCHEDULER_BC_PUSH_DRIFT_ENABLED` — the `bc.push-drift` cron (polled hourly, fires once a day, recorded in `scheduler_run`) needs this AND `bc.write_enabled`. **Blast radius:** the cron compares every linked item each day and queues only those whose values differ from what BC last accepted, up to `bc.drift_cap` a day. With an empty ledger every item differs, so turning both on before a bulk run writes up to `bc.drift_cap` items a day until all have gone once. Kept off until the first bulk applies had been checked (Denis, 2026-09-24); **on in production since 2026-12-08** (bulk applies 12-01 and 12-04; 1 item differed that day). Declared on `worker` and `web`: set it on both (`up -d worker web`), since `/scheduler` reads web's copy |
| `scheduler.eudamed_certregister_enabled` | bool | `False` | `SCHEDULER_EUDAMED_CERTREGISTER_ENABLED` |
| `scheduler.eudamed_certregister_interval_days` | int | `30` | `SCHEDULER_EUDAMED_CERTREGISTER_INTERVAL_DAYS` |
| `scheduler.eudamed_sweep_interval_days` | int | `90` | `SCHEDULER_EUDAMED_SWEEP_INTERVAL_DAYS` |

Seven scheduler flags default off: expiry emails, expiry re-discovery, the
coverage scan, re-onboarding, mail polling, the EUDAMED certificate
register and the BC drift re-push (the email discovery rung is `discovery.email_rung_enabled`, above,
not a scheduler key). An empty
`ingest_watch_dir` makes the monthly ingest tick a no-op.

`scheduler.ingest_catalogue` defaults to `LJ`. There is one Business Central and
one catalogue; the tag is a leftover, single-valued, and not a choice.

### `suggest`: Suggest items on Review

| Key | Type | Default | Env var |
|---|---|---|---|
| `suggest.max_pages` | int | `6` | `SUGGEST_MAX_PAGES` |
| `suggest.max_shortlist` | int | `600` | `SUGGEST_MAX_SHORTLIST` |
| `suggest.rare_word_max_items` | int | `40` | `SUGGEST_RARE_WORD_MAX_ITEMS` |

For the `suggest.items` job (`docs/decisions.md`, 2026-12-09), which
passes them to `app/suggest_items.py`. `max_pages` is how many of the PDF's first pages go to
`models.suggest`; `max_shortlist` caps the catalogue rows sent with them, and
what the cap cuts is counted on the job result; `rare_word_max_items` is how
many item names a word of the printed maker, the file name or the text layer may
appear in and still pull items into the shortlist. Blast radius: changes what
Suggest items reads and costs; nothing else. More pages or rows cost more input
tokens per press; a higher word limit lets common words fill the shortlist and
the cap then cuts the rows the text layer found. No key is in any compose
service's `environment:` block, so a deployed stack runs the defaults.

### `source_priority`

`source_priority` (top level, dict of manufacturer → ladder, TOML only) is a
placeholder. A manufacturer's own playbook `source_priority` supersedes it.

## Related

- [handlers.md](handlers.md) — what consumes these at run time
- [architecture.md](../architecture.md) — where each process reads config
- [runbook.md](../runbook.md) — which variables the compose file sets
- [backup.md](backup.md) § 7 — the `BACKUP_*` keys; `scripts/backup.sh` reads them from `.env`, `app/config.py` never does
- PRD §11 — the normative list


### `discovery.manufacturer_button_cap`

How many groups one press of the manufacturer page's **Search for documents**
button queues. Blast radius is a click, not a cron: nothing reads this except
`POST /manufacturers/{name}/discover`.

25 is measured, not chosen. Against the live registry 2026-09-02: 365 of 367
manufacturers have uncovered groups, the median has **3**, and 84% have 25 or
fewer — so one press finishes most suppliers outright. The tail is what the cap
is for: HENRY SCHEIN has 809 and INSTITUT STRAUMANN AG 329, and at `discovery.topk`
of 3 an uncapped press on Henry Schein queues up to 2.400 fetches, most of them
against one domain at the 2s politeness interval — hours of serialised fetching
from a single click.

Raising it raises the cost and queue depth of one press proportionally. Lowering
it below the median (3) makes the button useless for most suppliers.


### `scheduler.expiry_rediscover_enabled` / `_cap`

On expiry, go back to the manufacturer's own sources and look for a newer
document instead of only drafting a letter.

**Blast radius: this is the switch that starts unattended fetching.**
`DISCOVER_HOLD` cannot protect this path — the hold is read only in
`app/handlers/resolve.py`, which gates RESOLVE from *emitting* `discover.group`.
A cron that enqueues `discover.group` directly bypasses it entirely. That is why
the flag defaults to `False` and why it is separate from
`expiry_email_enabled`: chasing by letter and looking again ourselves are two
decisions, and turning on one must not start the other.

The cap is per tick and measured. On 2026-09-02 the live registry held 86
production documents expiring or already lapsed inside a 30-day horizon — all 86
lapsed, 65 on their own stated date and 21 on the five-year staleness review —
across 6 manufacturers. Those 86 documents cover **431 groups**, because one
document covers many, so an uncapped daily tick would queue roughly 1.300
fetches. Groups are ordered never-discovered first then least recently
discovered, so consecutive ticks walk the backlog rather than repeating its
head; whatever the cap leaves behind is reported as `rediscover_pending` on the
tick result, never dropped silently.


### `scheduler.coverage_scan_enabled` / `_cap`

The coverage cron: groups holding no production document go through DISCOVER,
capped per day.

**`DISCOVER_HOLD` does not stop this, and that is a deliberate ruling** (Denis,
2026-09-02: keep the flags separate). The hold is read in exactly one place,
`app/handlers/resolve.py`, where it stops RESOLVE *emitting* `discover.group`. A
cron that enqueues one directly never consults it. There are therefore three
independent switches for automatic discovery and no master one:

| Switch | Stops |
|---|---|
| `DISCOVER_HOLD` | RESOLVE emitting discovery after an ingest |
| `scheduler.coverage_scan_enabled` | the daily coverage backfill |
| `scheduler.expiry_rediscover_enabled` | the re-look when a document lapses |

To stop all unattended fetching you must set all three. Neither button (per item,
per manufacturer) is affected by any of them — those are a person pressing.

25/day matches `discovery.manufacturer_button_cap` on purpose: the cron should
read as a trickle behind whatever someone is already doing by hand. Measured
2026-09-02, 6.732 groups hold no production document and 6.693 have never been
discovered at all, so 25/day is roughly a nine-month backfill. Raising it
shortens that proportionally and raises the daily fetch load; the politeness
lease (one fetch per domain per `fetch.politeness_ms`) is what actually bounds
throughput on any single manufacturer.

## `bc` — writing back into Business Central

| Key | Env | Default | Blast radius |
|---|---|---|---|
| `bc.write_enabled` | `BC_WRITE_ENABLED` | `false` | The only gate between this repo and data inside a system we do not own. False everywhere except the one machine that runs it for real: `bc.push` still computes and reports its diff, sends nothing, and builds no client (so a preview never logs in). Turning it on makes the item button and the bulk apply write; the hourly drift cron also needs `scheduler.bc_push_drift_enabled`. **Off as of 2026-09-24 by Denis's decision** -- turned on later, deliberately |
| `bc.base_url` | `BC_BASE_URL` | `""` | The company-scoped OData root b-s.si issued. The writable fields are on its `dataitems` page; `allitems` is read-only and must never be the target. Empty means `ingest.run` with `source: bc_odata` gets no client and refuses rather than reading an empty catalogue |
| `bc.username` / `bc.password` | `BC_USERNAME` / `BC_PASSWORD` | `""` | A Windows domain account, written `DOMAIN\user` (in `.env` use single quotes, `BC_USERNAME='DENTALIA3\dentalia.mdr'`: single-quoted values are literal in compose's `.env` format). BC logs in with **NTLM inside `Negotiate`**, measured 2026-09-24; Basic is refused and never sent. Both empty sends no `Authorization` header at all. **Blast radius of a wrong password:** a domain account locks after a few failed logins, so the first refusal is remembered per worker process and the same pair is never sent again until a restart (`BcAuthRejected`); every BC job then fails fast and dead-letters, and fixing the value needs a worker restart anyway |

| `bc.drift_cap` | `BC_DRIFT_CAP` | `1000` | Items the drift cron may queue per day. Every linked item is compared daily (the `/bc-push` preview's comparison, `bc_push.pending_changes`) and only changed ones are queued, longest-waiting first, so this caps PATCHes, not the comparison; the rest go the next day. It bounds a mistake in the rule to one day's items. Until 2026-12-01 it sized a rolling window over the oldest push, which never rotated because unchanged items write no ledger row |

`pteWarehouseURL` is built from `web.public_base_url` and `web.bc_link_key`, not
from anything here — it is the same link `web/item_link.py` serves and the same
key `web/access.py` checks.
