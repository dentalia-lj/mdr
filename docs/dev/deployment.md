# Deploying to a client server

**Status:** live, written 2026-09-14. Owns **first install on a machine that is
not a dev checkout**: what to collect beforehand, the bring-up order, every
combination of where the catalogue and the manufacturer master come from, how
the first documents get onto the server, and what to prove before handing over.

[runbook.md](../runbook.md) owns local development and day-to-day operation.
Where the two touch, this file names the runbook section instead of restating
it. If they disagree, the runbook wins on anything about a dev checkout and
this file wins on anything about a client server.

**Posture taken 2026-09-14 (Denis):** we install, with shell access to the
server. Postgres data and the document archive are bind-mounted to host paths.
Item and manufacturer masters come from files; the BC-direct route is usable
from the CLI with the warnings in § 6.4 understood.

---

## 0. Collect these before you touch the server

| Thing | Why it blocks | Where it goes |
|---|---|---|
| SSH access to the server, and a GitHub account with read access to the repository | The server clones and pulls through the deployer's forwarded SSH agent, and `scripts/deploy.sh` reads the checkout's git metadata (§ 1.2). No GitHub credential is stored on the server | — |
| Two host directories: Postgres data, archive | Compose refuses to start without the first; the second decides whether `down -v` can destroy the archive | `PGDATA_HOST`, the prod overlay in § 4 |
| A host directory for the corpus and the BC exports | The worker mounts it read-only; `backfill.scan` and `/ingest` both read it | `IMPORTS_HOST` |
| `ANTHROPIC_API_KEY` | Compose fails fast without it; every in-scope document escalates past T0 | `.env` |
| A web username + bcrypt hash | Caddy is the sole ingress and refuses to start without the hash | `.env` |
| Search key (`BRAVE_API_KEY`) | Only needed once discovery is unheld (§ 6.7). Inert while `DISCOVER_HOLD` is on | `.env` |
| Which source for **items**: file or BC OData | Decides § 6.4 | — |
| Which source for **manufacturers**: file or BC | Decides § 6.2. Today only the file route is reachable | — |
| How the corpus reaches the server | Decides § 6.6. Nothing in the tree speaks FTP or SFTP | — |
| Who reaches the UI, from where | Caddy binds loopback only out of the box (§ 7) | — |
| A webhook URL for failure alerts | The only mechanism that tells anyone a job dead-lettered without someone opening `/dead`. Compose passes it to `worker` and `web` | `ALERTS_WEBHOOK_URL` |

Two documents answer "what is this system" for the client: [what it does, EN](../2026-08-24-what-the-system-does-en.md) and [SL](../2026-08-24-what-the-system-does-sl.md). This file is for whoever runs the install.

---

## 1. Prerequisites on the server

- Linux host with Docker and Compose v2, git, and `python3`. Nothing of the
  system runs on the host: no Postgres, no Node, no app. `python3` is there
  only because `scripts/deploy.sh` hashes the checkout with it (standard
  library, any 3.x the tree runs on).
- `docker-buildx`, which Compose v2 builds through. Check with
  `dpkg-query -W docker-buildx`; on Ubuntu, `sudo apt install docker-buildx`
  in an interactive session if absent.
- Outbound HTTPS to `api.anthropic.com`, and to the search API once discovery is
  unheld. Nothing needs **inbound** internet.
- Disk: the archive grows with the corpus. The dev registry is 713 MB of archive
  against a 746 MB corpus ([state 2026-09-04](../state/2026-09-04.md)); budget
  for both, since the corpus stays on disk as the backfill's source.
- If BC OData is in play, the worker container must reach the BC host.
  Measured 2026-09-24 on the Dentalia server: BC answers at
  `mail.dentalia.si:7048` (`89.212.58.227`, IPv4 only, no AAAA), **plain HTTP**,
  reachable from the server and filtered from elsewhere, so it is allowlisted to
  the server's address. A container leaves through the host's NAT with the same
  source IPv4, so the allowlist admits it too: exercised 2026-09-24 from a
  throwaway `python:3.12-slim` container on the server, `allitems?$top=1`
  returned 200. **Plain HTTP is the rule, not a gap** (Denis, 2026-09-24,
  [decisions](../decisions.md)): an isolated integration inside a secure
  network, treated as safe; HTTPS will not be enabled and is not to be asked
  for again. The password never crosses in clear, because BC offers only
  `WWW-Authenticate: Negotiate` and accepts an NTLM token inside it; Basic and
  bare `NTLM` are both refused.

### 1.1 Directories

Follow the host's own convention rather than inventing one. On the Dentalia
server the application directories under `/srv` belong to the `deploy` group
(their own app lives in `/srv/dentalia`, `deploy:deploy`), so ours does too:

```bash
sudo usermod -aG deploy "$USER"              # then log out and back in
sudo mkdir -p /srv/compliance/{pgdata,archive,imports}
sudo chown -R "$USER":deploy /srv/compliance
sudo chmod -R g+rwX /srv/compliance
sudo find /srv/compliance -type d -exec chmod g+s {} +
```

The setgid bit makes everything created later inherit the group, so whoever
takes this over gets access by being added to `deploy`, with no `chown` and no
downtime. Owning it as one person instead means every host-side action,
including reading a backup, needs `sudo` for anyone else. Two residues: the
Postgres data directory is written by the postgres container as its own uid,
and both images run as root, so container-written files land root-owned either
way. The group buys the directories a person actually works in: `imports` and
`archive`.

### 1.2 Getting the code there

The server runs from a **git clone of `git@github.com:dentalia-lj/mdr.git`**,
not an rsync and not shipped images. `scripts/deploy.sh` reads the checkout's
git metadata unconditionally, so a tree without `.git` stops at its first
command, and `--check` included.

**How the server reads a private repository without a stored credential.** The
person deploying logs in with SSH agent forwarding, and `git` on the server
authenticates to GitHub with that person's own key, through the connection.
Nothing is written to the server, and access ends when they log out. Deploys are
manual, so someone is always logged in when one runs.

Why not a deploy key: it is the narrowest credential GitHub offers (read-only,
one repository) and would let the server pull unattended, but only a
repository admin can add one, and we are collaborators, not admins (2026-09-25).
If an admin adds one later, generate it on the server, give it an ssh alias,
point `origin` at the alias, and everything below stays the same. Pushing from a
workstation straight into the server was also considered and rejected: the
server could then run commits that exist nowhere but on that workstation.

The one cost of forwarding: while you are connected, root on the server can use
your agent to authenticate as you. It is our server and our session, so that
is accepted.

Once, as the user that will run the stack:

```bash
# your machine
eval "$(ssh-agent -s)"; ssh-add ~/.ssh/<your GitHub key>
ssh -A <user>@<server>

# on the server
ssh -T git@github.com
git clone git@github.com:dentalia-lj/mdr.git /srv/compliance/app
```

The first `ssh -T` asks to trust GitHub's host key. Accept only if the
fingerprint matches the one GitHub publishes
(`SHA256:+DiY3wvvV6TuJJhbpZisF/zLDA0zPMSvHdkr4UvCOqU` for ED25519, checked
against `api.github.com/meta` on 2026-09-25). It then greets the GitHub
account whose key was forwarded.

Optional, on your machine, so that `ssh <alias>` is all it takes:

```
# ~/.ssh/config
Host dentalia
    HostName <server>
    User <user>
    ForwardAgent yes
    AddKeysToAgent yes
```

and in `~/.bashrc`, so every terminal has an agent:
`[ -z "$SSH_AUTH_SOCK" ] && eval "$(ssh-agent -s)" >/dev/null`.

**No `--depth`.** A shallow clone cannot check out an earlier commit, and the
rollback (runbook § Deploy the working tree, "Rolling back") does exactly that.

**When it fails:**

| Symptom | Cause | Fix |
|---|---|---|
| `Could not open a connection to your authentication agent` (on your machine) | No agent runs in this terminal | `eval "$(ssh-agent -s)"`, then `ssh-add` |
| `git pull` on the server: `Permission denied (publickey)` | Logged in without `-A`, or the agent holds no key | On the server `ssh-add -l` must list your key. If it says it cannot connect, reconnect with `ssh -A`; if it lists nothing, `ssh-add` on your machine |
| `ssh -T git@github.com` greets a user without access to the repo | The forwarded key is a different GitHub account | Load the key of an account that is a collaborator on the repo |
| `You are not currently on a branch` | A rollback checked out an older commit | `git checkout main`, then `git pull` |
| `dubious ownership` | The checkout was created with `sudo` | `git config --global --add safe.directory /srv/compliance/app` |

Done on the Dentalia server 2026-09-25: cloned to `/srv/compliance/app` this
way.

## 2. What the stack is

`docker compose up -d` brings up, in dependency order:

| Service | What | Image |
|---|---|---|
| `postgres` | Queue + registry + fetch ledger + audit, one database | `postgres:16` |
| `migrate` | One-shot, applies pending `migrations/*.sql`, exits 0 | worker image |
| `worker` | Claim → dispatch → finish loop. **Runs the crons too** | `Dockerfile` |
| `web` | Producer UI + read API, connects as the write-less `dentalia_api` role | `Dockerfile.web` |
| `caddy` | HTTP Basic reverse proxy, the sole ingress | `caddy:2.11.9` |

`postgres` and `caddy` run stock images that `scripts/deploy.sh` never pulls;
a `caddy` tag change, or a new Postgres minor release on the floating
`postgres:16` tag, needs the manual step in § 5.1.

**There is no `scheduler` service.** The ten crons run on the queue as perpetual
self-deferring `scheduler.tick` jobs, re-armed on every worker start by
`arm_crons` ([app/workers/runner.py](../../app/workers/runner.py)). Starting the
worker starts the crons.

`test` (profile `test`) and `greenmail` (profile `email-dev`) are development
services. Neither belongs on a client server.

## 3. `.env`

Copy [.env.example](../../.env.example) and work through it. Three groups.

**First, the thing that makes most of that file a lie on a server.**
`docker-compose.yml` declares **no `env_file:`**, so `.env` is used only to
interpolate `${VAR}` into the compose file. A key reaches a container **only if
compose names it in that service's `environment:` block**. Most of
`app/config.py`'s surface is not named there: verified 2026-09-14,
`UPLOAD_MAX_MB`,
`GATE_THRESHOLD_HIGH`/`MED`, `MODELS_*`, `RESOLVE_NAME_*`, `DISCOVER_*`,
`FETCH_*`, `BUDGET_*`, `QUEUE_*`, `STORAGE_ADAPTER` and `SOURCE_ADAPTER` appear
zero times in it. Setting any of those in `.env` changes nothing; the dataclass
default in `app/config.py` wins. What IS wired: `DATABASE_URL`,
`ANTHROPIC_API_KEY`, `BRAVE_API_KEY`, `ALERTS_WEBHOOK_URL`, `DISCOVER_HOLD`,
`EXTRACT_MODE`, `BATCH_POLL_INTERVAL_S` (since 2026-09-28), `STORAGE_LOCAL_ROOT`, `STORAGE_BASE_URL`, every `SCHEDULER_*`
key (a test pins that one), the `WEB_*` keys and the `IMPORTS_HOST` /
`PGDATA_HOST` / `API_PORT` interpolations. `tests/test_compose_config.py` guards
only the `SCHEDULER_*` half. So **treat `.env` as the wired list, not as
`app/config.py`**: if a client install genuinely needs one of the unwired keys,
add it to that service's `environment:` block in the same change -- do not put it
in `.env` and assume.

**Quoting.** Compose expands `$name` inside unquoted and double-quoted `.env`
values, and does it silently: measured 2026-09-25, an unquoted bcrypt hash
`$2a$14$abc...` arrived as `$2a$14` with the rest gone. Single-quoted values are
taken literally. So single-quote every value that can contain `$` or `\`: the
web password hash, `BC_USERNAME` (`'DOMAIN\user'`), and any password you did not
generate yourself (`IMAP_PASSWORD`, `BC_PASSWORD`). `$$` also works, and is what
the dev `.env` uses.

**Passwords that end up in a connection string.** `POSTGRES_PASSWORD` and
`DENTALIA_API_PASSWORD` are pasted unescaped into a `postgresql://user:pass@...`
URL, so `@ : / # % ?` in either breaks the connection. Generate both as hex:
`openssl rand -hex 24`.

Three groups of what you do set:

### 3.1 Compose refuses to start without these

| Key | Note |
|---|---|
| `PGDATA_HOST` | Host directory for Postgres data. No default since 2026-09-11 |
| `ANTHROPIC_API_KEY` | `${ANTHROPIC_API_KEY:?}` in the worker env |
| `DENTALIA_WEB_PASSWORD_HASH` | `docker run --rm -it caddy:2.11.9 caddy hash-password`, then type the password at the prompt, and **single-quote** the result in `.env`. Not `--plaintext`, which leaves it in shell history and `ps`; and not `docker compose run caddy`, which needs this very hash to start and pulls up the whole stack behind it |

### 3.2 Set these or regret it later

| Key | Default | Why it matters on a client server |
|---|---|---|
| `IMPORTS_HOST` | `./imports` | Where the corpus and BC exports live on the host. Mounted read-only into `worker` and `web` |
| `IMPORTS_HOST_ABS` | empty | Absolute host path of the same directory; compose turns it into `WEB_PATH_REWRITES` so document links resolve without a per-request hash |
| `COMPOSE_PROJECT_NAME` | the directory's name | In `/srv/compliance/app` that is `app`, which names every container `app-worker-1` and every volume `app_...`. Set `compliance` before the first `up`: changing it later leaves the old containers and volumes behind |
| `POSTGRES_PASSWORD` | `dentalia` | Only takes effect on the **first** `up` (initdb). Change it before the stack ever starts. Hex only, see above |
| `DENTALIA_API_PASSWORD` | `dentalia_api` | **Read § 3.3 before changing this** |
| `DENTALIA_WEB_USER` | `admin` | The Basic auth login |
| `API_PORT` | `8000` | Host port Caddy publishes on |
| `BRAVE_API_KEY` | empty | Discovery's search credential. Inert while `DISCOVER_HOLD` is on |
| `WEB_API_KEYS`, `WEB_BC_LINK_KEY` | empty | **Empty disables the caller class it names.** No `WEB_BC_LINK_KEY` means `/item/*` 404s outright, so the BC item-card hyperlink does not work |
| `WEB_PUBLIC_BASE_URL` | empty | Absolute base prefixed onto document URLs in the item payload. Required if the webshop backend embeds our links |
| `BC_BASE_URL`, `BC_USERNAME`, `BC_PASSWORD`, `BC_WRITE_ENABLED`, `BC_DRIFT_CAP` | empty, `false`, `1000` | On `worker` since 2026-09-24; `BC_WRITE_ENABLED` also on `web`, credentials deliberately not. Username `'DOMAIN\user'`, single-quoted. Before `BC_WRITE_ENABLED=true`, set `WEB_PUBLIC_BASE_URL` and `WEB_BC_LINK_KEY`: the worker builds `pteWarehouseURL` from them. After changing any, `docker compose up -d worker web` |
| `ALERTS_WEBHOOK_URL` | empty | Wired into `worker` and `web`. Empty means a dead-lettered job is announced nowhere and somebody has to open `/dead` |
| `SCHEDULER_INGEST_WATCH_DIR` | empty | Empty makes the monthly ingest a documented no-op (§ 8) |

Everything else in `.env.example` is tuning with a working default. Do not
change thresholds at install time; [config-reference.md](config-reference.md)
carries the blast radius of each key.

### 3.3 The `dentalia_api` password trap

[migrations/008_api_role_dev_password.sql](../../migrations/008_api_role_dev_password.sql)
gives `dentalia_api` the literal password `dentalia_api` when the role has none,
so that `docker compose up` works out of the box. `DENTALIA_API_PASSWORD` in
`.env` changes only the **connection string** compose hands to `web`. Set it
without touching the role and `web` cannot connect; leave both alone and the UI
runs on a password that is published in this repository.

On a client server, after `migrate` has run and before anyone uses the UI:

```bash
pw=$(openssl rand -hex 24)
printf "ALTER ROLE dentalia_api PASSWORD '%s';\n" "$pw" \
  | docker compose exec -T postgres psql -U dentalia -d dentalia
echo "DENTALIA_API_PASSWORD=$pw" >> .env
unset pw
docker compose up -d web
```

The password travels on stdin only: `printf` is a shell builtin, so it never
appears in `ps`, and the history records the command, not the value. Nobody has
to see or paste it. An `ALTER ROLE ... PASSWORD '...'` typed on the command line
puts the password in both. Run this way on the Dentalia server, 2026-09-25.

`web`'s health check does not prove it worked: `/healthz` is deliberately
database-free. A read-API call does, since it answers from the database as
`dentalia_api` (`200` or a JSON `404` = connected; `500` = the role and `.env`
disagree):

```bash
k=$(sed -n 's/^WEB_API_KEYS=//p' .env | cut -d, -f1)
curl -s -w '\n%{http_code}\n' -H "X-API-Key: $k" http://127.0.0.1:8000/api/items/TEST-0/documents
unset k
```

**It stays set.** `dentalia_api` is a cluster-global role while 008 runs once
per database, so every fresh database migrated in the same cluster runs 008
again: `schema-drift` on every `scripts/deploy.sh` and `--check`, the test
suite's database, `scripts/bringup-rehearsal.sh`. Until 2026-09-18 it did so
with an unconditional `ALTER ROLE ... PASSWORD`, which put the literal back over
a real password on the next deploy (measured: the stored verifier changed
across one `schema-drift` run). 008 was edited in place that day, by ruling, to
set the literal only when the role has no password; a set password is left
alone, pinned by `tests/test_migration_api_role.py`.

### 3.4 Adding, rotating or removing a web API key

`WEB_API_KEYS` is a comma-separated list; each value is one consumer's
`X-API-Key` (the `service` caller class, `web/access.py`). Erpium's webstore
key belongs here. A new consumer gets its **own** key, added beside the
existing ones, so nobody else's calls break. `read -s` keeps the key off the
screen and out of shell history (it is in `sed`'s arguments for the instant
`sed` runs, so a `ps` at that moment would see it):

```bash
cd /srv/compliance/app
cp -p .env .env.bak-$(date +%F)                                  # -p keeps .env's permissions
read -rs -p 'New key: ' K; echo
sed -i "s|^WEB_API_KEYS=\(.\+\)$|WEB_API_KEYS=\1,$K|; s|^WEB_API_KEYS=$|WEB_API_KEYS=$K|" .env
unset K
grep -c '^WEB_API_KEYS=' .env                                        # expect 1
sed -n 's/^WEB_API_KEYS=//p' .env | tr ',' '\n' | grep -c .          # keys now
docker compose up -d web                                             # not restart: env changes need up -d
docker compose exec -T web sh -c 'echo "$WEB_API_KEYS" | tr , "\n" | grep -c .' </dev/null
```

The last two counts must agree. `up -d web` recreates only `web`: a few
seconds of downtime, and the in-memory rate counters reset. Generate a key
with `python3 -c "import secrets; print(secrets.token_urlsafe(32))"`, or use
the one the consumer sends; never put a key in a document you hand over, send
it separately.

**Check it** from outside, with the new key (a JSON `200` with `manufacturers`;
`401 valid X-API-Key required` means the key is not in the list `web` sees):

```bash
read -rs -p 'Key: ' K; echo
curl -s -o /dev/null -w '%{http_code}\n' -H "X-API-Key: $K" https://api.cw.dentalia.si/api/manufacturers
unset K
```

To compare keys without printing them, compare fingerprints:
`printf %s "$K" | sha256sum | cut -c1-12` for the key in hand, and
`sed -n 's/^WEB_API_KEYS=//p' .env | tr , '\n' | while read -r k; do printf %s "$k" | sha256sum | cut -c1-12; done`
for the server's list.

**Rotate** = add the new value, let the consumer switch, then remove the old
one. **Remove** = edit the line in `.env` by hand (delete the value and its
comma), then `docker compose up -d web`. An empty `WEB_API_KEYS` switches the
whole `service` class off; it never means "allow everyone".

## 4. Persistence

Postgres data is already a host bind (`PGDATA_HOST`). The archive is **not**:
`docker-compose.yml` declares it as the named volume `archive_data`, which
`docker compose down -v` deletes and which a host backup tool will not see as a
directory. On a client server, bind both.

[docker-compose.prod.yml](../../docker-compose.prod.yml) ships in the repository
(since 2026-09-18). Turn it on in the server's `.env`:

```bash
COMPOSE_FILE=docker-compose.yml:docker-compose.prod.yml
ARCHIVE_HOST=/srv/compliance/archive
```

It does three things, each explained in its header: binds the archive to
`ARCHIVE_HOST` for `worker` (read-write) and `web` (read-only); caps `worker`
at `mem_limit: 3g`, because the first server has no swap and shares its kernel
with Dentalia's production app, and an OOM kill should land inside our
container rather than wherever the kernel picks; and rotates every default
service's json-file log at 10 MB x 5. The 3g is sized from that host's free
memory, not from a measured worker peak: read
`docker compose exec worker cat /sys/fs/cgroup/memory.peak` after the first
backfill and move it with evidence.

Compose is documented to merge a service's `volumes` by **target path**, so
the overlay's binds replace the `archive_data` mounts rather than adding to
them. Checked with Compose v5.3.0 on dev, and with Compose 2.40.3 on the
Dentalia server on 2026-09-25 before its first `up`. On any other host **prove
it on that host's Compose before the first `up`**, because an additive merge
would leave the archive in the volume and nothing would say so:

```bash
docker compose config | grep -i archive
```

Expect the host path twice and the string `archive_data` nowhere. The overlay does not
restate the `/imports` mounts: those already follow `IMPORTS_HOST`.

**Backup** was ordered separately (offer 2026092301, 2026-09-28) and has its
own document: [backup.md](backup.md). It backs up the archive and imports
from `ARCHIVE_HOST` and `IMPORTS_HOST` in `.env`, so nothing here changes for it.

## 5. First `up`

```bash
docker compose up -d            # postgres -> migrate -> worker, web, caddy
docker compose ps               # every service healthy, `migrate` exited 0
```

The first `up` builds both images on the server: about 3 GB for the worker,
several minutes on the Dentalia server, done 2026-09-25 alongside their live
app without trouble. `caddy` reports `healthy` about 30 seconds after it
starts; until 2026-09-25 its check asked `localhost`, which on a host where
Docker gives containers IPv6 resolves to `::1`, where Caddy's admin API does not
listen, so a working proxy read `unhealthy` forever.

`migrate`'s log warns that `storage.local_root './archive' is relative` and that
archived files are "lost on container restart". Ignore it: `migrate` never
archives anything, and `worker`, the service that does, runs with
`STORAGE_LOCAL_ROOT=/archive` (seen on the 2026-09-18 fresh-cluster rehearsal,
§ 9).

`docker compose up -d` does **not** pick up code changes on a running stack;
only the `test` service bind-mounts the repo. Use
[scripts/deploy.sh](../../scripts/deploy.sh) for every update after the first
install: it builds, dumps the database to `backups/`, migrates, restarts, then
**proves** the running images match the tree and the database matches
`migrations/`. Each run leaves a line in `backups/deploy.log` naming the commit,
the one it replaced and the dump taken before it; that line is the rollback
(runbook § Deploy the working tree, "Rolling back").

### 5.1 Updating a running server

```bash
# your machine: an agent holding your GitHub key, forwarded with -A
eval "$(ssh-agent -s)"; ssh-add ~/.ssh/<your GitHub key>
ssh -A <user>@<server>

# on the server
cd /srv/compliance/app
git pull
./scripts/deploy.sh
```

`deploy.sh` never fetches: it verifies the images against **the checkout**, so
a forgotten `git pull` still prints "Deployed and verified", against old code.
Pull first, every time.

Four kinds of change it does not carry, because they live outside what it
rebuilds and restarts:

- **The `caddy` image tag in `docker-compose.yml`** (2.8 -> 2.11.9 on
  2026-11-25). Caddy runs a stock image that `deploy.sh` never pulls. After a
  pull that changed the tag:
  ```bash
  docker compose pull caddy
  docker compose up -d --no-deps caddy    # recreates it on the new image
  docker compose exec caddy caddy version # confirm
  ```

- **A Postgres minor release.** `postgres:16` is a floating tag, so a new
  16.x (security fixes) reaches the server only by pulling it by hand; no
  commit changes anything. A minor release reuses the data directory as it is
  (the release notes say "A dump/restore is not required for those running
  16.X"), but there is one database and no replica, so the recreate takes it
  away for roughly 10-30 seconds. Stop `worker` first: on a lost connection it
  exits by design, and a job it was running stays `running` until the
  30-minute visibility timeout before it is retried. `web` opens a connection
  per request and recovers by itself; requests in the gap, the webshop API's
  included, fail. Avoid minute :07, when the hourly backup runs; for a dump
  taken immediately before, run `./scripts/backup.sh hourly` first.
  ```bash
  docker compose pull postgres
  docker compose stop worker                 # graceful: finishes or releases its job
  docker compose up -d --no-deps postgres    # recreates it on the new image
  docker compose ps postgres                 # wait for (healthy)
  docker compose start worker
  docker compose exec postgres psql -U dentalia -d dentalia -Atc "select version()"
  ```
  Then read the release's "Migration to Version 16.x" section for REINDEX
  advice and check it against the indexes the schema has. For 16.16
  (checked 2026-11-25, server on 16.15) the only affected kind in use is GIN:
  `item_mirror_name_trgm` (`gin_trgm_ops`, 5 MB), reindex recommended only if
  corruption is suspected, and cheap either way:
  `docker compose exec postgres psql -U dentalia -d dentalia -c "REINDEX INDEX CONCURRENTLY item_mirror_name_trgm"`.
  No `bpchar` columns and no `pg_trgm` GiST indexes, and `pg_trgm` ships in
  the image, so its rebuild comes with the pull.

- **`Caddyfile` or `caddy/users/`.** `deploy.sh` restarts `worker` and `web`
  only. After a pull that touched either, `docker compose restart caddy`, then confirm the
  container reads the new file (`docker compose exec caddy grep -c X-Robots-Tag
  /etc/caddy/Caddyfile`). Measured 2026-09-30 on dev (Docker 20.10): plain
  `up -d caddy` keeps the running container and its old config, and a running
  container keeps reading the file as it was before `git pull` replaced it; a
  restart re-mounts it and reads the new one. Not `up -d --force-recreate`
  without `--no-deps`: that also starts the one-shot `migrate`, outside
  `deploy.sh` and its dump.
- **`playbooks/*.json`.** The running pipeline reads playbooks from the
  database, not the files (§ 6.3), so a pulled JSON change sits unused.
  `docker compose run --rm worker python -m app.cli playbooks drift` shows what
  differs, and § 6.3 applies it.

Exercised on the Dentalia server: updates have run there by this loop since the
2026-09-25 install (at `1d248bc` on 2026-09-30), and it is run daily in development.

## 6. Bring-up order

Steps 1, 3, 4 and 7 never change. Only 2, 5 and 6 branch on where the data comes
from. The order itself is not negotiable: two of these steps were discovered by
running [scripts/bringup-rehearsal.sh](../../scripts/bringup-rehearsal.sh)
against an empty database, and both fail *silently* when skipped.

| # | Step | Branches? |
|---|---|---|
| 1 | `migrate` (automatic, the `migrate` service) | no |
| 2 | **Manufacturer master** into `vendor_master` | yes, § 6.2 |
| 3 | `manufacturers seed --apply` | no, § 6.3 |
| 4 | `playbooks sync` | no, § 6.3 |
| 5 | **Items** into `item_mirror` | yes, § 6.4 |
| 6 | **Documents** into the archive | yes, § 6.6 |
| 7 | Unhold discovery | no, § 6.7 |

### 6.1 Why the order is what it is

- `manufacturer_bc_code` is foreign-keyed to `vendor_master`, so the playbook
  seed cannot run before step 2. **The readable refusal only covers a totally
  empty master**: the guard in `app/manufacturer_seed.py` is `if not
  vendor_rows`, so a master that loaded but is missing even one code a playbook
  claims still dies on the raw `ForeignKeyViolation: Key (code_source,
  code)=(LJ, 001)`. That is a live risk with a client-supplied export, not a
  theoretical one -- the 81 playbooks in the tree claim **90 distinct BC codes** (38 and 46 until 2026-09-29, 43 and 51 until 2026-09-30, 47 and 55 until 2026-10-01, 49 and 57 until 2026-10-15, 79 and 87 until 2026-11-16, 80 and 89 until 2026-12-10),
  and the last recorded check that every claimed code is in the master covered 39
  codes on 2026-08-26 (migration 049's own comment). If step 3 dies on an FK, the
  fix is the missing vendor row, not the playbook.
- `manufacturers seed` writes **no aliases**: 381 manufacturers and 0 alias
  rows. `playbooks sync` writes them. Without it RESOLVE matches nothing and
  every group comes out unnamed, while every step reports success.
- `item_group.canonical_manufacturer` is effectively write-once (RESOLVE
  short-circuits on an existing link). A vendor master landing *after* the first
  ingest produces a split-brain no later import repairs; `regroup --apply` is the
  only way back.

### 6.2 Step 2: the manufacturer master

**Route A — file (the working route).** `Proizvajalci.xlsx`, columns `Šifra` and
`Ime`, 390 rows on the last delivery.

In the browser: `/import` → the vendors lane → dry-run preview naming every
added, renamed and disappeared code → Apply. This is `vendor.import`
([app/handlers/vendor_import.py](../../app/handlers/vendor_import.py)) and the
worker does the write; the web role holds no grant on `vendor_master`.

From the shell, same reader, same diff, same rename refusal:

```bash
docker compose run --rm worker python -m app.cli vendor-master \
    --file /imports/Proizvajalci.xlsx              # dry run
docker compose run --rm worker python -m app.cli vendor-master \
    --file /imports/Proizvajalci.xlsx --apply
```

A vendor import deliberately emits nothing, so **a later re-import that adds
codes leaves `manufacturer_alias` stale** until `playbooks sync` runs again; the
confirm screen says which and names the command. At install time step 4 covers it.

A code re-pointed at a different manufacturer is **refused** unless you pass
`--allow-renames`. That refusal is the guard against the write-once problem
above; do not reach for the flag without reading what it would move.

**Route B — BC `allmanufacturers`, from the CLI** (since 2026-10-05). The same
diff, apply and rename refusal, fed from BC's manufacturer page instead of the
file. It needs `BC_BASE_URL` and the `BC_*` login on the worker (§ 3). It only
reads BC: the page is not writable.

```bash
docker compose exec -T worker python -m app.cli vendor-master --from-bc          # dry run
docker compose exec -T worker python -m app.cli vendor-master --from-bc --apply
docker compose exec -T worker python -m app.cli manufacturers seed --apply       # entities for new codes, file aliases into the database
docker compose exec -T worker python -m app.cli playbooks sync                   # aliases, before the next item ingest
```

Measured on live BC 2026-10-05: 390 manufacturers with `code`, `name`,
`systemId`. Against the server's mirror that day: one code added in BC
(`10204` EKOM, 2 items, both non-device), one gone from BC (`10198`, no name, no
items), no renames. Until that day `BC_MANUFACTURER_PROFILE` guessed `no` for the
code. The guard raised on the first live record instead of importing 390 nameless
codes, which is how the guess was found. **No browser route yet.** The `/import`
manufacturer card takes a file only.

### 6.3 Steps 3 and 4: playbooks (no branch)

The 80 playbook JSON files ship in the repository, so they exist on a fresh
server whatever the data sources are. They are the seed; after import the
database holds the bodies (migration 050) and the UI edits them.

```bash
docker compose run --rm worker python -m app.cli manufacturers seed          # dry run, read the orphan report
docker compose run --rm worker python -m app.cli manufacturers seed --apply
docker compose run --rm worker python -m app.cli playbooks sync
```

Expected on a fresh database, verified 2026-09-03: 390 vendor codes → 381
manufacturers → 445 aliases. **Zero aliases after step 4 means step 4 did not
run**; nothing else reports it.

**Step 4 lands more than aliases, which is why step 6 depends on it.** The
playbook bodies in the database are what `backfill.scan` reads for
`skip_backfill`, `companion`, `exclude` and `coverage_map`, and what T0 reads for
its parse templates (`app/extract/t0_layout.py`, `app/playbooks.py::load_raw`,
both through the database once a source is set). None of those raise when
absent; they degrade to "no rule". Scan a corpus before step 4 and NEODENT's
invoices are not left out, Komet's coverage map is not read, and T0 falls back to generic
extraction -- silently, and at full LLM price.

**A playbook added later for a manufacturer the vendor master already
created** (the normal case after install) goes through the same two commands,
`manufacturers seed --apply` then `playbooks sync`. Before 2026-09-29 the seed
left that manufacturer's code marked as derived, so the playbook claimed no
code and `sync`'s brand guard refused its own name, aborting the whole sync
(found adding BOTISS on the Dentalia server). The seed now marks a code the
playbook names on the same manufacturer as the playbook's, and reports it as
"claimed by a playbook".

New manufacturers are authored in the browser afterwards (`/onboarding`, or
*Start a playbook* on `/manufacturers/{name}`), not by editing files on the
server. See [playbook-authoring.md](playbook-authoring.md).

### 6.4 Step 5: the catalogue

**Route A — upload, in the browser.** `/import` → items lane → the job runs as a
**dry run** and returns a preview → Apply. Nothing is written until Apply. Limits: `.xlsx`,
`.xlsm`, `.xls`, `.csv` (`EXPORT_SUFFIXES`), and `UPLOAD_MAX_MB` (25 by default).

**Route B — a file already on the server.** `/ingest` lists `.csv`/`.xlsx` under
the imports mount (two levels deep, 200 entries) and also accepts a typed path.
This is the route for a file that arrived over SFTP: drop it in `IMPORTS_HOST`
and pick it in the browser. A relative path resolves against the imports
directory, an absolute one is used as-is.

Or from the shell, a dry run first. `"dry_run": true` works for a file on the
server as it does for an upload: the job reports the diff and writes nothing.

```bash
docker compose run --rm worker python -m app.cli enqueue ingest.run \
    "ingest:dry:$(date +%F)" \
    --payload '{"source":"csv","ref":"/imports/Artikli.xlsx","catalogue":"LJ","dry_run":true}' \
    --priority interactive
docker compose exec -T postgres psql -U dentalia -d dentalia -At -c "
  SELECT status, (result - 'skipped_sample' - 'anomalies_preview')::text
  FROM job WHERE dedupe_key LIKE 'ingest:dry:%' ORDER BY id DESC LIMIT 1"
# then the same enqueue with key "ingest:$(date +%F)" and no dry_run
```

The file needs the columns `Št.`, `Opis`, `Šifra proizvajalca`,
`Dobaviteljeva št. artikla` and `Razred medicinskega pripomočka`; a missing one
fails the job with the list of what it found. `Opis za iskanje` is optional
since 2026-09-25: it is only the fallback for a blank `Opis`, and the September
export left it out. Other columns are ignored.

**Route C — BC OData, from the CLI only.** `app/handlers/ingest.py` builds an
HTTP client only when `cfg.bc.base_url` is non-empty; with it empty the adapter
raises `NotImplementedError` rather than reading anything. The `BC_*` keys are
on `worker` since 2026-09-24 (§ 3), so set them in `.env` and recreate the
worker. **The job runs in the long-lived `worker`, not in the container that
enqueues it**: the earlier advice to pass `-e BC_…` on the enqueue command never
reached the handler, because `cli enqueue` only inserts a row.

```bash
docker compose up -d worker    # picks up BC_* from .env
docker compose run --rm worker python -m app.cli enqueue ingest.run \
    "ingest:bc:$(date +%F)" \
    --payload '{"source":"bc_odata","catalogue":"LJ","ref":"http://mail.dentalia.si:7048/proddentalia-NAS/api/dentalia/api/v1.0/companies(25ccc3d7-63f8-ec11-9e03-00155d012200)/allitems"}' \
    --priority interactive
```

> **`ref` must be an absolute URL string.** `BcApiAdapter._pages()` hands
> `self.ref` straight to httpx and follows `@odata.nextLink` from there. The
> `bc_odata` option on the `/ingest` **form** sends `{"company", "delta_since"}`
> instead, and nothing converts that into a URL, so the browser route cannot
> work. Use the CLI.

> **The manufacturer property is `manufacturerCode`, settled 2026-09-25.**
> Until then `LJ_ODATA_PROFILE` read `pteManufCodePrimary`, on an answer from
> b-s.si dated 2026-09-07. Measured on live BC from the server, 200 items:
> `manufacturerCode` is filled on all 200 and equals the export's
> `Šifra proizvajalca` on all 100 we hold; `pteManufCodePrimary` (the export's
> `Šifra proizvajalca (primarni)`) is filled on 14 and equals neither
> ([sample](../samples/bc-api-2026-09-25-allitems.json)). The guard checks
> presence, not emptiness, so the old mapping would have mirrored the catalogue
> with no manufacturer and reported success. No BC ingest had run.

> **A full read pages.** Every GET asks BC for `Prefer: odata.maxpagesize=1000`
> and follows `@odata.nextLink`; the read timeout is 120 s per page
> (`app/adapters/bc_client.py`). Until 2026-10-02 it asked for no page size and
> waited 30 s, and the first full read (dry run, job 23718) timed out on all five
> attempts: BC was building the whole catalogue as one response. The 2026-09-24
> and 09-25 checks read 1 and 200 items and never met it. Measured live the same
> day from the server: BC applies the preference (`preference-applied`, a
> `nextLink`) and costs **about 0.058 s per record whatever is asked for** --
> `$select` of the six profile fields cuts a record from 6 KB to 0.26 KB but
> not the time -- so a 1.000-record page takes ~58 s. Content checked on one
> page: all 1.000 carry `no`, `description` and `manufacturerCode`, 361 a
> device class; 758 are in the mirror and all 758 carry the same manufacturer
> as the 09-25 export. **The full read, run the same day (dry run, job 23729),
> took ~3 min 50 s for 20.027 items in 21 pages**: the first page ~60 s, every
> later one ~8 s. So the ~19 minutes extrapolated from the first page did not
> hold. Read the duration from the worker log, not the job row:
> `job.finished_at` records the handler's start
> (`[job-finished-at-is-claim-time]`). The weekly procedure is in the
> [runbook](../runbook.md#business-central-weekly-sync-and-the-first-write).

> **There is no delta.** Nothing builds an OData `$filter`; `delta_since` is read
> by the web form and by nothing else. Every OData run is a full catalogue read.
> When delta lands it must key on `systemModifiedAt`, not
> `lastDateTimeModified` — they are two years apart on the sampled item.

`catalogue` in the payload must be exactly `LJ`. Nothing validates it: there is
no CHECK on `item_mirror.catalogue` and INGEST compares it to nothing, so a slip
tags every mirrored row under a value no report looks for.

Whatever the route, INGEST reports counters rather than going quiet: `seen`,
`changed`, `unchanged`, `non_md`, `md_unknown`, `missing_mfr_ref`,
`mfr_ref_prose`, `skipped`. Read them on `/ingest` or in `job.result`. An empty
BC response raises rather than reporting "every item unchanged".

### 6.5 What a first ingest does next

INGEST fans out one `resolve.group` per changed item, so a first run leaves
thousands of pending jobs. That is expected. `DISCOVER_HOLD` defaults to
**true** in compose (`${DISCOVER_HOLD:-true}`), which is what you want here:
RESOLVE builds the groups and emits no `discover.group`, so nothing web-searches
for documents that are about to be loaded from the corpus.

Two things will look wrong and are not:

- **The Documents page stays empty for a long time.** The queue drains
  breadth-first, so every `extract.doc` finishes before the first `validate.doc`
  runs, and only GATE writes documents (`[queue-breadth-first-stalls-output]`).
- **`pending` never reaches zero.** Ten of those pending jobs are the perpetual
  crons. Judge a run by `failed`/`dead` being zero, not by an empty queue.

### 6.6 Step 6: the documents

Two doors, and only two:

| Door | Volume | Who |
|---|---|---|
| `/upload` | One PDF per submit, 25 MB, magic-byte checked | Office staff, for a document that arrives by mail or from a supplier |
| `backfill.scan` | A whole folder | Us, at install, over the shell |

**Nothing in the tree speaks FTP or SFTP** (no `paramiko`, `pysftp` or `ftplib`
anywhere in `app/`). The pipeline never pulls from a supplier's server: the
files have to be placed on this server's filesystem first, by whatever means
their IT prefers — `rsync` over ssh, an sftp client, or a mount. Put them under
`IMPORTS_HOST`, one directory per manufacturer, and they appear to the worker as
`/imports/...`.

The straightest way to fill that directory is
[`scripts/mirror-mdr-site.py`](../../scripts/mirror-mdr-site.py), which pulls the
client's own publication at `www.dentalia.si/mdr-dokumentacija` (76 brand
folders, 2771 files, ~2 GB read 2026-09-21) into
`$IMPORTS_HOST/dentalia-web/<BRAND>/...`. It runs on the host, needs nothing but
python3, re-runs conditionally on `Last-Modified`, deletes nothing, and prints
the `backfill.scan` commands when it finishes. Runbook § *Mirroring the site
publication* has the flags and the caveats.

Then one job per brand folder:

```bash
docker compose run --rm worker python -m app.cli enqueue backfill.scan \
    "backfill:GC:$(date +%F)" \
    --payload '{"drive_folder": "/imports/dentalia-sftp/GC"}' --priority interactive
```

Rules that are not optional, each of which has cost someone a day:

- The path is the one the **worker container** sees (`/imports/...`), never a
  host path.
- **One brand folder per job.** The archive buckets under the scanned folder's
  own name, so a scan pointed at the corpus root files everything under that
  root's name with no manufacturer in the path. Cost and failure also isolate
  per brand.
- Only `*.pdf` is walked (case-insensitively). Word, Excel and image files in
  those folders are not picked up, with the one exception of Komet's two
  declared index files.
- A folder that does not exist, or holds no PDFs, **fails the job** rather than
  reporting `scanned: 0`.
- A playbook may carry `skip_backfill`, which refuses the folder outright and
  dead-letters on purpose. None does today; NEODENT did until 2026-12-04 and now
  carries an `exclude` rule, which leaves named files out of the scan.
- Re-scanning is nearly free: a `content_hash` already in `fetch_log` is never
  re-emitted. The corollary is in § 10.

Expect this to cost money: a fresh database dedupes against nothing, so the
whole corpus is extracted at full price. Measured $0.041 per document **in sync
mode**, so a 1.300-PDF corpus is roughly $40-55. On the Dentalia server's first brand
(STRAUMANN, 13 PDFs, 2026-09-28) it was **$0.074 per PDF** in sync mode, at the
official Sonnet 5 price ($2/$10 per MTok): 11 of 13 escalated to T2. The ledger
logged $0.093, because the price table still carried $3/$15 until that day. The budget keys are **display
only** -- they show on the KPI board and stop nothing.

`EXTRACT_MODE=batch` (compose default `sync`) roughly halves that through the
Batch API, and it is the obvious lever to reach for once you see the estimate.
It ran live on dev on 2026-08-13 and on the Dentalia server on 2026-09-28;
see below for why it is the wrong mode for a backfill.

**Use sync for a backfill; batch cannot be timed.** Measured on the Dentalia
server 2026-09-28, wave 1 (17 brands, 784 PDFs) in batch mode: all 728 T1
(Haiku) batches ended within minutes, but the 538 T2 (Sonnet 5) batches returned
**nothing in 2.5 hours**, with the first still `in_progress` at Anthropic and no
incident on their status page. Anthropic says "most batches completing within
1 hour" and expires a batch after 24 hours, and that is the whole guarantee.
Since about 70% of these PDFs escalate to T2 (81% on dev), a batch backfill
waits on the slowest queue for most of its documents. The wave was switched to
sync (`EXTRACT_MODE=sync`, `docker compose up -d --scale worker=2 worker`) and
the waiting batches cancelled, which Anthropic does not bill for a request not
yet sent to the model. Two sync workers then ran about 11 PDFs a minute.
Switching drops the batch work: a waiting job restarts its extraction from T0
in sync and pays T1 again (about $0.01 a document). `BATCH_POLL_INTERVAL_S`
(on `worker` since that day, default 900 s) only decides how often a waiting
job asks; 60 is sensible if batch is used at all.

After the switch the waves ran in sync with one worker: waves 1 and 2
(1.274 PDFs, 2026-09-28/29) cost **$25.60** together, about $0.02 per PDF on
Sonnet 5 then 5.5; wave 3 (230 PDFs, 2026-09-30) ran about 6 PDFs a minute at
$0.027 per PDF. Folders full of scans cost more: on the server 185 of
DENSTPLY's 405 PDFs, 62 of DURR DENTAL's 85 and 33 of DENTAURUM's 37 have no
text layer, so every page goes to the image tiers.

**Since the extraction ladder (2026-10-12) these figures are history.** T1 runs
on Haiku 5.5, a field the text proves stops there, the rest goes to a cheap
Haiku 5.5 image read, and Sonnet reads only what neither settles: on the
2026-10-08 evaluation (cached reads) 7 to 10 of 79 text documents reached
Sonnet, against 55 of 79 before, and 24 of 34 scans. Re-measure per PDF on the
first wave after the deploy (`/status` → Spend, per label). In batch mode
(`EXTRACT_MODE=batch`) each of these steps is its own batch, so a document
waits on up to four batches in turn (`doc-class`, `T1`, `T2-first`, `T2`), and
a text document's image reads see pages 1-4 rather than the pages its open
fields point at (`docs/dev/limits.md`). Sync stays the mode for a backfill.

**Before a wave, find the legal names its folders print.** A document whose
printed manufacturer no alias knows stops as `manufacturer-unresolved`, and its
article numbers are never compared. Adding the alias afterwards and running
`revalidate --name` costs nothing (no model call; runbook, "A printed name
needs an alias"), so this step saves a loop, not money. A model-free count of
the first two pages of every PDF, read-only, run inside the worker:

```python
# docker compose cp scan.py worker:/tmp/scan.py
# docker compose exec -T worker python /tmp/scan.py "KERR" "EURONDA"
import collections, pathlib, re, sys
import pymupdf
from app import db, manufacturers
NAME = re.compile(r"([A-Z0-9][\w&.,'\- ]{1,60}?\b(?:GmbH(?: & Co\.? KG)?|S\.p\.A\.?|SpA|"
                  r"S\.r\.l\.?|Srl|Inc\.?|Corporation|AG|SE|SAS|SA|Ltd\.?|LLC|A/S|B\.V\.|"
                  r"N\.V\.|Oy|AB|d\.o\.o\.))(?=[\s,;)]|$)", re.I | re.M)
with db.connect() as conn:
    conn.execute("SET TRANSACTION READ ONLY")
    for folder in sys.argv[1:]:
        seen = collections.Counter()
        for p in pathlib.Path("/imports/dentalia-web", folder).rglob("*"):
            if p.suffix.lower() != ".pdf":
                continue
            try:
                doc = pymupdf.open(p)
                text = "\n".join(doc[i].get_text() for i in range(min(2, doc.page_count)))
            except Exception:
                continue
            seen.update({manufacturers.normalize(m.group(1)) for m in NAME.finditer(text)})
        print("==", folder)
        for name, n in seen.most_common(8):
            print(f"{n:4} {name[:60]:60} -> {manufacturers.resolve_canonicals(conn, name) or 'UNKNOWN'}")
```

Read the output with care: notified bodies (BSI, TÜV SÜD, DNV MEDCERT, IMQ)
and distributors (Dentalia d.o.o. itself) print legal names too. Add a name
only when it recurs in its own brand's folder and belongs to that
manufacturer; confirm the entity (a web search is enough) and that its BC code
is the one BC already assigns (`manufacturer_bc_code`), since an alias never
moves an item. Measured 2026-09-30 before waves 3/4: 14 aliases and 4 new
playbooks (commit `1d248bc`). After the wave, the first card on
`/data-quality` lists whatever is still unresolved, with evidence.

Keep the catalogue ahead of the corpus for a second reason beyond § 6.1:
`backfill.scan` enqueues its `extract.doc` at the queue's bare `sweep` default
while the documented ingest runs `interactive`, so ingest and its `resolve.group`
fan-out win the claim. That ordering is what lets a backfilled document match
items at all -- VALIDATE resolves a `group_id`-null document against `item_group`
live, so a document extracted before its manufacturer's items are grouped has
nothing to match and stages instead.

### 6.7 Step 7: unhold discovery

Once the corpus has drained and the registry knows what it already holds:

```bash
# in .env: DISCOVER_HOLD=false, then
docker compose up -d worker
docker compose run --rm worker python -m app.cli regroup --manufacturer IVOCLAR            # dry run
docker compose run --rm worker python -m app.cli regroup --manufacturer IVOCLAR --apply
```

Per manufacturer, deliberately. Discovery fires only for the groups the corpus
did not cover. Discovery produces review debt rather than coverage — measured,
47% of groups produce a candidate and 4 of 69 documents cleared without a human
— so widen it as fast as someone is reviewing, and no faster.

## 7. Ingress

Caddy publishes on **loopback only**, both stacks:
`127.0.0.1:${API_PORT}` and `[::1]:${API_PORT}`. On a server that means the UI
is reachable from the server itself and nowhere else, which is almost never what
the office needs. `web` publishes no port of its own and must not be given one:
Caddy holds the Basic auth, and `web/access.py` is default-deny behind it.

Three ways to open it, in descending order of what we control:

1. **Publish Caddy on the LAN interface too**, from the prod overlay
   (`- "10.0.0.5:8000:8000"`). Basic auth over plain HTTP on their LAN.
   Simplest; no certificate. Note what an overlay can and cannot do here:
   **compose merges `ports` additively and offers no subtraction**, so this ADDS
   a publish and the two loopback binds stay (harmless). Dropping them means
   editing `docker-compose.yml` itself, which is why `docker-compose.dev.yml`
   exists in the first place -- see its header comment.
2. **Their reverse proxy in front** of Caddy, terminating TLS on a hostname
   their staff already trust. Keep Caddy: it is the authority on the two
   non-browser caller classes (`/item/*?k=`, `X-API-Key`).
3. **Tunnel or VPN**, no published port at all.

`/archive/*` is deliberately staff-only at both layers. Do not exclude it.

**The Dentalia server takes option 2, with two names** (2026-09-18,
[server audit](../2026-09-18-server-audit.md) § 6.1). Their host Caddy sends
`cw.dentalia.si` (office) and `api.cw.dentalia.si` (webshop backend, BC item
link, document files) to `127.0.0.1:8000`. Our `Caddyfile` narrows the API
name to the machine paths (runbook § Web UI, "The API name"). The API name is
hardcoded in our `Caddyfile`; renaming it means editing that rule and the test
beside it.

**Live since 2026-09-30.** The host Caddy block from the
[server audit](../2026-09-18-server-audit.md) § 6.1 is in place; both names
carry Let's Encrypt certificates. Checked from outside the same day:
`cw.dentalia.si/` 401, `api.cw.dentalia.si/` 404 `Not found`, `/healthz` 200 on
both, a bogus `X-API-Key` or a forged `X-Forwarded-User` refused, and
`team.dentalia.si` unchanged. The office UI is therefore on the public internet
behind Basic auth, with no rate limit (`tasks/followups.md`
`[public-surface-rate-limit]`). Their host Caddy: `systemctl reload caddy`,
never `restart`; ours in compose is the § 5.1 `docker compose restart caddy`.

The machine surface, checked the same day against `https://api.cw.dentalia.si`
(keys read from `.env` on the server, never on a command line):

| Caller | Request | Answer |
|---|---|---|
| none | every `/api/*` route, incl. the four `/api/manufacturers*`; `/documents/{id}/file` | 401 from Caddy |
| none, or wrong `k` | `/item/{ref}`, `/item/{ref}/documents.zip` | 404 |
| `X-API-Key` | `/api/items/{ref}/documents` (plain, `?view=customer`, batch), `/api/documents/{id}`, `/api/kpi`, all four `/api/manufacturers*` | 200 JSON, links absolute on the API name |
| `X-API-Key` | `/documents/{id}/file` | 200 `application/pdf` |
| `?k=` | `/item/{ref}` page, `/item/{ref}/documents.zip` | 200 HTML, 200 zip |
| `X-API-Key` | `/archive/*`, `/api-reference` on the API name | 404 (the name rule) |

That table is the 2026-09-30 reading. Since 2026-10-08 **Open** on the item
page goes to `/item/{ref}/documents/{id}?k=` and works on the link key alone,
like **Download all** ([web.md](web.md) § Rules). Measured on the server after
the `3a0af4b` deploy, from BC's own URL: 21 items, items with a `/` (`%2F`)
and Č/Š/Ž names included, page 200, zip 200, every Open a PDF;
`/documents/{id}/file` with only the key still 401. Since 2026-09-30 the `Caddyfile` sends
`X-Robots-Tag: noindex, nofollow` on every response and answers `/robots.txt`
with `Disallow: /` on both names; on the server that takes a pull and `docker compose restart caddy`
(§ 5.1), not `deploy.sh` alone.

The SSH tunnel still works and needs no DNS or certificate:

```bash
ssh -N -L 8100:127.0.0.1:8000 <user>@91.98.42.140
# browser: http://127.0.0.1:8100   (127.0.0.1, not localhost: Windows tries ::1 first)
```

Port 8100 locally because a dev checkout's own Caddy holds 8000.

Set `WEB_PUBLIC_BASE_URL=https://api.cw.dentalia.si` **before the first BC
push**. That base is written into the links `bc.push` stores in Business
Central, so changing it afterwards leaves every link already pushed pointing at
the old name.

## 8. The automatic stages

Crons arm themselves on every worker start. `/scheduler` shows each one's
**Armed** state, when it last ran, and a **Re-arm** button for one that
dead-lettered. Note that `coverage-scan` is armed by `arm_crons` alone -- no
migration seeds it, unlike the other nine -- so a database that never started a
worker has nine.

**Run-now exists for three crons, and one of them does real work regardless of
its flag.** `web/scheduler_view.py::_run_now_payload` answers `report.weekly`,
`email.poll` **and `eudamed.certregister`**, and the certregister button enqueues
a pull whether or not `SCHEDULER_EUDAMED_CERTREGISTER_ENABLED` is set,
deliberately ("the flag gates the cron, not a person"). So a click while poking
around during § 9 fires a real multi-call fetch of the public EUDAMED register.
Know that before you hand the screen to anyone.

| Cron | Poll | Live on a fresh install? |
|---|---|---|
| `ingest.monthly` | 6h | **No** — a documented no-op until `SCHEDULER_INGEST_WATCH_DIR` is set |
| `expiry-scan` | 1h | Yes. Email drafting gated by `SCHEDULER_EXPIRY_EMAIL_ENABLED` (off) |
| `failure-monitor` | 1h | Yes. Re-onboarding gated by `SCHEDULER_FAILURE_REONBOARD_ENABLED` (off) |
| `coverage-scan` | 1h | **No** — gated by `SCHEDULER_COVERAGE_SCAN_ENABLED` (off). This is the one that sends uncovered groups through DISCOVER unattended, capped by `SCHEDULER_COVERAGE_SCAN_CAP`. `DISCOVER_HOLD` does **not** gate it |
| `report.weekly` | 1h | Yes |
| `email.poll` | 15m | **No** — needs IMAP credentials, `EMAIL_POLL_SINCE` (the deploy day; without it the poll dead-letters rather than read the mailbox's history) and `SCHEDULER_EMAIL_POLL_ENABLED`. Read-only: it never marks, moves or deletes mail. On in production since 2026-10-06 |
| `eudamed.certregister` | 6h | **No** — gated by `SCHEDULER_EUDAMED_CERTREGISTER_ENABLED` (off). The tick runs and emits nothing |
| `eudamed.sweep-due` | 1h | Yes. It only marks manufacturers due (`due_at`); it emits no sweep |
| `health-watch` | 5m | Yes |
| `ingest.bc-weekly` | 6h poll, **fires once a week** (Monday from 00:00 UTC) | **No** — gated by `SCHEDULER_BC_INGEST_ENABLED` (off, 2026-12-09) and `BC_BASE_URL`. Replaces the weekly sync run by hand; adds manufacturers new in BC before the items (2026-12-28). Turn on: set the flag true, `docker compose up -d worker web`. Turn off: set it false, same command, and cancel a pending `ingest.run` whose dedupe key starts `ingest.run:sched:LJ:bc:` |
| `bc.push-drift` | 1h poll, **fires once a day** | **Yes, since 2026-12-08** (Denis): needs BOTH `BC_WRITE_ENABLED=true` (since 2026-10-06) and `SCHEDULER_BC_PUSH_DRIFT_ENABLED=true` (since 2026-12-08, after the bulk applies of 12-01 and 12-04; 1 item differed that day). Turn off: set the flag false, `docker compose up -d worker web`, and cancel any pending `bc.push` job whose dedupe key starts `bc.push:drift:`. The day is recorded in `scheduler_run` since 2026-10-06: before that, the per-day dedupe key held only while the day's jobs were active, so the hourly poll re-queued the run once they finished |

Turning a gated cron on is a spend decision, not a config tidy-up: `coverage-scan` fetches and extracts, `eudamed.certregister` reaches a public register, and `email.poll` reads a mailbox. Turn them on one at a time, with someone watching `/scheduler` and the KPI board's spend tile.

To automate the monthly catalogue refresh, point
`SCHEDULER_INGEST_WATCH_DIR` at the directory their export lands in and set
`SCHEDULER_INGEST_GLOB`. The tick takes the lexicographically latest match once
per month. That is the hands-off route for a client who drops a new
`Artikli.xlsx` on the server every month.

## 9. Prove it before handing over

`deploy.sh --check` hashes the checkout with the host's `python3` (since
2026-09-18; before that it needed the dev-only `test` container):

```bash
./scripts/deploy.sh --check
docker compose exec -T worker python -m app.cli healthcheck --service worker
docker compose exec -T postgres psql -U dentalia -d dentalia -At -c "
  SELECT 'vendors', count(*) FROM vendor_master
  UNION ALL SELECT 'manufacturers', count(*) FROM manufacturer
  UNION ALL SELECT 'aliases', count(*) FROM manufacturer_alias
  UNION ALL SELECT 'items', count(*) FROM item_mirror
  UNION ALL SELECT 'groups', count(*) FROM item_group
  UNION ALL SELECT 'groups not named after a manufacturer',
         count(*) FROM item_group g
         WHERE g.canonical_manufacturer <> ''
           AND NOT EXISTS (SELECT 1 FROM manufacturer m
                           WHERE m.canonical_name = g.canonical_manufacturer)
  UNION ALL SELECT 'documents', count(*) FROM document
  UNION ALL SELECT 'failed jobs', count(*) FROM job WHERE status IN ('failed','dead')"
```

Every line must be non-zero except **groups not named after a manufacturer**
and **failed jobs**, which must be zero -- and **documents**, which stays zero
until step 6 has drained.

**Why that group query.** `canonical_manufacturer` is `text NOT NULL`
(migration 002) and RESOLVE's `_alias_lookup` self-seeds a miss by inserting the
raw BC code as its own canonical name, so a group RESOLVE could not name is
called `011`, never null. A NULL check cannot fail, and
`scripts/bringup-rehearsal.sh`'s own step-8 assertion has that hole. The query
asks whether any group carries a name that is not a manufacturer's
`canonical_name`. Groups with an empty name are excluded: they hold catalogue
rows with no manufacturer code at all (INGEST counts them as
`manufacturer_code_blank`), 2 groups from `Artikli 3.7.2026.xlsx`, and no import
order can name them.

Until 2026-09-18 this line asked whether a group was named by a code present in
`vendor_master`, and said to expect 0. That cannot hold: CEFLA's BC code is the
string `CEFLA`, its own name, so its 226 correctly named groups matched on the
fresh install and 220 on dev.

A non-zero count means step 4 did not run, or the vendor master landed after the
first ingest. `regroup` refuses a group that already carries a document link, so
this gets harder to repair the longer it runs.

**Rehearsed 2026-09-18 on an empty cluster**, as a throwaway compose project on
dev with this overlay on, the real `Proizvajalci.xlsx` and
`Artikli 3.7.2026.xlsx`, discovery held and a deliberately invalid Anthropic key
(so any LLM call in this path would have failed visibly; none did). All 70
migrations applied; `web` came up on 008's literal; steps 2-5 gave 390 vendor
codes, 381 manufacturers (38 with a playbook body), 445 aliases then 446 after
ingest (the self-seed of the empty code), 15.958 items and 8.427 groups; the
ingest reported `seen` 19.091, `non_md` 3.133, `md_unknown` 11.693,
`missing_mfr_ref` 7.082, `mfr_ref_prose` 364; the 15.958 `resolve.group` jobs
drained in about 8 minutes with one worker; 0 failed or dead, 0 `discover.group`,
10 scheduler ticks, no drift. Office pages answered 200 as staff through the web
role; a real `dentalia_api` password set per § 3.3 survived `schema-drift` and a
`web` restart. Not exercised: documents (step 6) and discovery (step 7).

**Installed on the Dentalia server 2026-09-25**, commit `7f3c7ce`, compose
project `compliance`, in the order above. Steps 1-5 matched the rehearsal: 390
vendor codes, 381 manufacturers (38 with a playbook), 445 aliases. The catalogue
was the September export `Artikli.xlsx`: `seen` 19.342, `non_md` 3.374,
`md_unknown` 11.635, `missing_mfr_ref` 7.168, `mfr_ref_prose` 345, so 15.968
items and 8.412 groups; the `resolve.group` fan-out drained in 4 min 24 s with one worker.
0 unnamed groups (1 group with no manufacturer code at all), 0 failed or dead,
0 `discover.group`, 10 armed crons, `deploy.sh --check` verified, the office
pages checked through the tunnel. Done since: documents (step 6, backfill
2026-09-28 to 2026-10-01), ingress (§ 7, 2026-09-30), the first IMAP poll
(2026-10-05; every 6 hours since 2026-10-06), the first BC read (2026-10-02,
applied 2026-10-06) and the first BC write (2026-10-06). Not yet: discovery
(step 7; `DISCOVER_HOLD=true`).

**Failed or dead jobs need reading, not just counting.** GATE raises rather than
stages when a required field has no value, or when its evidence carries no
verbatim, tier or confidence (`app/handlers/gate.py::_require_complete_evidence`),
so a heterogeneous first backfill can dead-letter a document whose archived file
and other fields are perfectly good. Open each one at `/jobs/{id}`.

Then, in the browser, and as staff rather than over psql -- the counts above run
as the owner role and prove nothing about the web role's grants, and
`schema-drift` cannot either, since it diffs against a scratch database built
from the same migrations: the status board, `/staging`, `/manual`, `/documents`,
`/manufacturers`, `/scheduler` (ten armed crons) and `/emails` each render, a
document opens its PDF from `/archive/...`, and `/upload` accepts one file end to
end.

## 10. Failure modes, ranked by how likely they are to bite

| Symptom | Cause | Fix |
|---|---|---|
| `web` unhealthy, cannot connect to Postgres | `DENTALIA_API_PASSWORD` changed without the `ALTER ROLE`, or the role reset by a 008 older than 2026-09-18 (a stale worker image still carries one) | § 3.3 |
| A key set in `.env` has no effect | Compose declares no `env_file`, and most of `app/config.py` is in no `environment:` block | § 3: add the key to that service, or pass `-e` |
| Compose refuses to start | `PGDATA_HOST`, `ANTHROPIC_API_KEY` or `DENTALIA_WEB_PASSWORD_HASH` missing | § 3.1 |
| Every group unnamed, playbooks bind nothing | `playbooks sync` skipped, or the vendor master landed after the first ingest | `playbooks sync`, then `regroup --apply` per manufacturer |
| `manufacturers seed` refuses | `vendor_master` empty | Step 2 first |
| BC ingest mirrors items with no manufacturer | The profile reads a property BC leaves empty; `pteManufCodePrimary` did until 2026-09-25 (§ 6.4) | Compare a live record with the export before trusting a BC ingest |
| `backfill.scan` dead-letters | Wrong path, host path instead of container path, empty folder, or a `skip_backfill` playbook | § 6.6 |
| A deleted `extract.doc` job strands its document forever | `fetch_log` already records the hash, so a re-scan never re-emits it | Delete the `fetch_log` rows with the jobs, and only while no `document` references them (`fetch_log.doc_id`) |
| The archive vanishes | `docker compose down -v` on a named-volume install | § 4, bind it |
| The office cannot reach the UI | Caddy is loopback-only | § 7 |
| The registry looks empty mid-run | Breadth-first drain | § 6.5, wait |

## 11. Not covered here

- **Backup and restore.** Built as a separate order (decision row 2026-09-28):
  hourly verified database dumps on the server, off-site copies once the
  Storage Box exists. Everything, including every restore command, is in
  [backup.md](backup.md). § 4 names the two directories that hold everything.
- **TLS.** The v0 posture is Basic auth on loopback. § 7 lists the options; none
  is implemented in the repo.
- **Real logins.** Decisions record `user:admin` unless a trusted proxy sets
  `WEB_TRUSTED_USER_HEADER`. See `WEB_REQUIRE_AUTHENTICATED_USER`.
- **BC drift re-push.** Writes are live since 2026-10-06
  (`BC_WRITE_ENABLED=true`; first write on 605275, a six-item push on
  2026-10-07). The daily drift cron (`SCHEDULER_BC_PUSH_DRIFT_ENABLED`) is on
  since 2026-12-08, after the bulk applies of 12-01 and 12-04. [limits.md](limits.md)
  carries the detail.
- **A second Business Central.** There is one BC, one article numbering, one
  pipeline. Do not reintroduce a catalogue choice.

## Related

- [runbook.md](../runbook.md) — local development, the full CLI, route-by-route UI
- [troubleshooting.md](../troubleshooting.md) — known failure modes at runtime
- [config-reference.md](config-reference.md) — every key, default and blast radius
- [limits.md](limits.md) — what the system will not do, and why
- [2026-09-03-bc-api-integration.md](../2026-09-03-bc-api-integration.md) — the BC endpoints, field map and open questions
- [scripts/bringup-rehearsal.sh](../../scripts/bringup-rehearsal.sh) — the bring-up order, executable
