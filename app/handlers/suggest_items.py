"""`suggest.items`: read a Review document and store the items it looks like it
covers (docs/decisions.md, 2026-12-09).

The web Review panel enqueues one job per press, for a staged document with no
canonical manufacturer. The handler reads the archived PDF's first pages,
builds a rule-made shortlist of catalogue items (`app.suggest_items`), asks the
model once which of them the document covers, checks the answer, and appends
one `item_suggestion` row.

It never links anything and never writes `document`, `item_document` or
`evidence` (invariant 1). The answer is UI context only (invariant 12,
candidate ranking): never evidence, never a GATE or VALIDATE input, never
re-read by another stage. It emits nothing.
"""

from __future__ import annotations

import dataclasses
import json
import logging
import pathlib
from urllib.parse import unquote, urlsplit
from urllib.request import url2pathname

import pymupdf

from app import suggest_items as si
from app.config import load_config
from app.extract import economics
from app.extract.economics import CallCost, Usage
from app.handlers import register
from app.import_folders import folders_for_docs
# Re-exported: the panel's read lives in the PDF-free module so the web image
# can import it (the web never imports this handler).
from app.item_suggestions import latest_suggestion  # noqa: F401
from app.results import Result

log = logging.getLogger("dentalia.handler.suggest_items")

#: The model call's ledger label (`CallCost.tier`).
COST_LABEL = "suggest"


def _eligible(conn, doc_id: int) -> dict | None:
    """The document when it is still what the button is offered for: staged,
    with no canonical manufacturer. Otherwise None."""
    row = conn.execute(
        "SELECT doc_id, status, canonical_manufacturer, archive_url, content_hash, "
        "       source_url FROM document WHERE doc_id = %s",
        (doc_id,),
    ).fetchone()
    if row is None or row["status"] != "staged" or row["canonical_manufacturer"]:
        return None
    return row


def _archive_file(archive_url: str, cfg) -> pathlib.Path:
    """The archived file for `archive_url`, under `cfg.storage.local_root` or
    `cfg.web.imports_dir` (the worker mounts /imports read-only, and the web
    already trusts both roots).

    `archive_url` is a `file://` URI, a bare absolute path, or
    `storage.base_url`/path when one is configured (LocalFsStore). Anything
    resolving outside both roots is refused (PermissionError); a file that is
    not there raises FileNotFoundError. The handler stores either as an
    `unreadable` answer. The web's `_resolve_archive_path` does the same first
    pass; it is not imported because it would pull FastAPI into the worker.
    Its rewrite and hash-search passes are not ported (docs/dev/limits.md)."""
    root = pathlib.Path(cfg.storage.local_root).resolve()
    roots = [root] + ([pathlib.Path(cfg.web.imports_dir).resolve()]
                      if cfg.web.imports_dir else [])
    base_url = (cfg.storage.base_url or "").rstrip("/")
    parsed = urlsplit(archive_url or "")
    if base_url and archive_url.startswith(base_url + "/"):
        stored = root / unquote(archive_url[len(base_url) + 1:])
    elif parsed.scheme == "file":
        stored = pathlib.Path(url2pathname(parsed.path))
    elif parsed.scheme == "":
        stored = pathlib.Path(archive_url)
    else:
        raise FileNotFoundError(f"archive_url {archive_url!r} is not a local file")
    target = stored.resolve()
    if not any(target.is_relative_to(r) for r in roots):
        raise PermissionError(f"archive_url {archive_url!r} is outside the archive roots "
                              f"{', '.join(map(str, roots))}")
    if not target.is_file():
        raise FileNotFoundError(f"archived file not found: {target}")
    return target


def _file_name(doc: dict) -> str:
    """The document's own file name, a bare basename: never a path, whose
    folders (IMPORTS, DENTALIA) would become search words. From `source_url`
    (`upload:<name>` for an upload), else the archive name without our
    `{hash12}__` prefix."""
    src = doc.get("source_url")
    if src:
        name = pathlib.PurePosixPath(unquote(urlsplit(src).path)).name
        if name:
            return name
    name = pathlib.PurePosixPath(unquote(urlsplit(doc.get("archive_url") or "").path)).name
    prefix = f"{(doc.get('content_hash') or '')[:12]}__"
    if doc.get("content_hash") and name.startswith(prefix):
        return name[len(prefix):] or name
    return name


def _printed_maker(conn, doc_id: int) -> str:
    """The manufacturer name the document prints, from its own readings. T0's
    "playbook identity" does not count (it is ours, not printed); a non-T0
    reading wins over a T0 one. Empty when none was read."""
    row = conn.execute(
        "SELECT value FROM evidence WHERE doc_id = %s AND field = 'manufacturer' "
        "AND coalesce(value, '') <> '' "
        "AND NOT (tier = 'T0' AND coalesce(verbatim, '') LIKE 'playbook identity%%') "
        "ORDER BY (tier = 'T0'), id LIMIT 1",
        (doc_id,),
    ).fetchone()
    return row["value"] if row else ""


def _text_layer(pdf: bytes) -> str:
    """The text layer of `pdf` (pass `first_pages` output, so the shortlist
    and the quote check read the pages the model sees, no more)."""
    with pymupdf.open(stream=pdf, filetype="pdf") as doc:
        return "\n".join(page.get_text() for page in doc)


def _usage_json(model_id: str, usage: Usage) -> dict:
    out = dataclasses.asdict(usage)
    try:
        out["cost_usd"] = float(CallCost(COST_LABEL, model_id, usage).cost)
    except economics.UnknownModelPricing:
        log.warning("suggest.items model=%s is UNPRICED in=%d out=%d",
                    model_id, usage.input_tokens, usage.output_tokens)
        out["cost_usd"] = None
    return out


def handle_suggest_items(conn, job: dict, *, client=None) -> dict:
    payload = job.get("payload") or {}
    doc_id = int(payload["doc_id"])
    asked_by = payload.get("asked_by") or ""
    r = Result()

    doc = _eligible(conn, doc_id)
    if doc is None:
        r.count("skipped_not_staged")
        r.note(f"document {doc_id} is no longer on Review without a manufacturer; not read")
        return r.as_dict()

    cfg = load_config()
    model = cfg.models.suggest
    try:
        raw = _archive_file(doc["archive_url"], cfg).read_bytes()
    except (FileNotFoundError, PermissionError) as exc:
        return _store_unreadable(conn, r, job, doc_id, asked_by, model, "archive", exc)
    try:
        pdf = si.first_pages(raw, cfg.suggest.max_pages)
        text = _text_layer(pdf)
    except pymupdf.FileDataError as exc:
        return _store_unreadable(conn, r, job, doc_id, asked_by, model, "pdf", exc)
    folders = folders_for_docs(conn, [doc_id]).get(doc_id, [])
    printed = _printed_maker(conn, doc_id)

    cands, cut = si.shortlist(
        conn, folders=folders, printed_maker=printed, file_name=_file_name(doc), text=text,
        cap=cfg.suggest.max_shortlist, rare_max=cfg.suggest.rare_word_max_items)
    r.count("shortlist", len(cands))
    r.count("shortlist_cut", cut)

    import anthropic

    if client is None:
        client = anthropic.Anthropic(api_key=cfg.connection.anthropic_api_key)
    try:
        message = client.messages.create(
            **si.request_params(model, pdf, cands, printed, folders))
    except anthropic.APIStatusError as exc:
        # The API refused this request as sent (400, 413): sending it again
        # gets the same answer. Rate limits, timeouts, 5xx and connection
        # errors re-raise and retry the normal way. Matched by status code,
        # not by subclass: older SDKs allowed by the pin lack a 413 class.
        if exc.status_code not in (400, 413):
            raise
        return _store_unreadable(conn, r, job, doc_id, asked_by, model, "request", exc,
                                 shortlist_size=len(cands))
    usage = Usage.from_message(message)
    r.count("input_tokens", usage.input_tokens)
    r.count("output_tokens", usage.output_tokens)

    parsed = si.parse_answer(message)
    answer, dropped = si.check_answer(parsed, cands, text)
    if parsed.outcome == "none" and answer.outcome == "cannot-tell":
        r.count("none_with_items")
    if not cands and answer.outcome == "none":
        # The catalogue was never shown, so "not one of our items" has no
        # basis. A cut shortlist is not empty and keeps its answer.
        answer = dataclasses.replace(answer, outcome="cannot-tell")
        r.count("none_without_shortlist")
    for key, n in dropped.items():
        r.count(f"dropped_{key}", n)

    # Decided (approved, rejected, retyped) while the model read: the panel no
    # longer exists, so the answer has nowhere to go.
    if _eligible(conn, doc_id) is None:
        r.count("skipped_not_staged")
        r.note(f"document {doc_id} was decided while it was being read; no row written")
        return r.as_dict()

    items = [dataclasses.asdict(p) for p in answer.items]
    _insert(conn, job, doc_id, asked_by, model, answer.outcome, answer.covers or None,
            items, len(cands), dropped, _usage_json(model, usage))
    r.count("suggestions_written")
    r.count("items_kept", len(items))
    r.note(f"document {doc_id}: {answer.outcome}, {len(items)} item(s) "
           f"from a shortlist of {len(cands)}")
    return r.as_dict()


#: The covers line of an `unreadable` row stored for a permanent failure:
#: fixed, never the exception's or the model's words.
UNREADABLE_COVERS = "The document could not be read."


def _insert(conn, job, doc_id, asked_by, model, outcome, covers, items, shortlist_size,
            dropped, usage) -> None:
    conn.execute(
        "INSERT INTO item_suggestion (doc_id, job_id, asked_by, model_id, outcome, covers, "
        "items, shortlist_size, dropped, usage) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
        (doc_id, job.get("id"), asked_by, model, outcome, covers, json.dumps(items),
         shortlist_size, json.dumps(dropped), None if usage is None else json.dumps(usage)),
    )


def _store_unreadable(conn, r: Result, job: dict, doc_id: int, asked_by: str, model: str,
                      kind: str, exc: Exception, *, shortlist_size: int = 0) -> dict:
    """A permanent failure (`kind`: archive, pdf or request) as an
    `unreadable` row, not a raise. Trying again cannot help, and a dead
    `suggest.items` would page and file a manual task on every Read again,
    for a button that only helps a person; the checkup still finds a missing
    archive file."""
    log.warning("suggest.items doc=%s unreadable (%s): %s", doc_id, kind, exc)
    _insert(conn, job, doc_id, asked_by, model, "unreadable", UNREADABLE_COVERS, [],
            shortlist_size, {}, None)
    r.count(f"unreadable_{kind}")
    r.count("suggestions_written")
    r.note(f"document {doc_id}: unreadable ({kind}): {type(exc).__name__}: {exc}")
    return r.as_dict()


register("suggest.items", handle_suggest_items)
