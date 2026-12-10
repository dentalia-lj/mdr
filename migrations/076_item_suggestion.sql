-- 076_item_suggestion.sql
-- Suggest items on Review (docs/decisions.md, 2026-12-09): what the `suggest.items`
-- job read off a Review document with no manufacturer, which catalogue items
-- it suggests, and how the answer was checked.
--
-- Regenerable, not registry: losing the table loses no work, the Review
-- panel's button reads again. A suggestion never links anything; only
-- `gate.apply` from Approve does. The model's words are UI context only
-- (invariant 12, candidate ranking): never evidence, never a GATE or VALIDATE
-- input, never re-read by another stage.
--
-- Rows are appended; the panel shows the newest per document.

CREATE TABLE item_suggestion (
  id             bigserial PRIMARY KEY,
  doc_id         bigint      NOT NULL REFERENCES document(doc_id),
  -- Soft reference, deliberately no FK (invariant 10 style): the row stands
  -- alone once every job row is gone.
  job_id         bigint,
  asked_by       text        NOT NULL,
  asked_at       timestamptz NOT NULL DEFAULT now(),
  model_id       text        NOT NULL,
  outcome        text        NOT NULL
    CHECK (outcome IN ('found','none','cannot-tell','unreadable')),
  covers         text,
  items          jsonb       NOT NULL DEFAULT '[]',
  shortlist_size int         NOT NULL,
  dropped        jsonb       NOT NULL DEFAULT '{}',
  usage          jsonb
);

-- The panel's read: the newest row for one document.
CREATE INDEX item_suggestion_doc_idx ON item_suggestion (doc_id, id DESC);

COMMENT ON TABLE item_suggestion IS
  'Suggest items on Review: the checked model answer for a document, newest row '
  'shown. UI context only, never evidence and never a link. Written by the '
  'suggest.items worker; regenerable.';

COMMENT ON COLUMN item_suggestion.items IS
  '[{item_ref, manufacturer, basis, quote, checked}]: the items kept after the '
  'shortlist and quote checks. checked is false on a scan, whose quotes cannot '
  'be checked against a text layer.';

COMMENT ON COLUMN item_suggestion.dropped IS
  'Counts of answer items the checks dropped: malformed, duplicate, '
  'not_on_shortlist, quote_not_found. Shortlist rows the cap cut are counted '
  'on the job result, not here.';

-- The web process is a job producer: it reads the newest row to render the
-- panel and enqueues `suggest.items`, and never writes a row itself.
GRANT SELECT ON item_suggestion TO dentalia_api;
