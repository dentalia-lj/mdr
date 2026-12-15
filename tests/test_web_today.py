"""Today, and the office menu (office UI redesign spec § 4 and § 7).

`/` stops being the KPI board and becomes the office's first screen: what is
waiting for a person, the coverage headline and the week's report. The board
itself moves to `/status` and is named "System status" in the operator group of
the menu. Since 2026-12-15 the page is a board of tiles, one number each, and a
list opens under the board when its tile is pressed (mockup
`docs/superpowers/specs/2026-12-15-today-layout-mockup.html`, variant A).

The menu is the second half of the same change. The top pulse strip goes: its
counts move into the four "Your work" entries, loaded the way `/_pulse` loaded
the strip, and the health signal becomes one line at the bottom of the sidebar.

Every count here is live. Nothing on this page is a write except the two
Failed buttons, which post to the routes `/dead` already owns.
"""

from __future__ import annotations

import html as html_mod
import json
import pathlib
import re
import uuid
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from psycopg.types.json import Json

from app.config import Web
from tests.conftest import TEST_API_URL as API_TEST_URL
from web.app import create_app


@pytest.fixture
def client(test_db_url, tmp_path):
    cfg = Web(api_database_url=API_TEST_URL, imports_dir=str(tmp_path))
    return TestClient(create_app(cfg))


def _text(page: str) -> str:
    """The page as a reader sees it: tags dropped, entities decoded,
    whitespace folded."""
    t = re.sub(r"<[^>]+>", " ", page)
    t = html_mod.unescape(t)
    return re.sub(r"\s+", " ", t)


def _section(page: str, section_id: str) -> str:
    """One `<section id=…>` of the page, markup and all."""
    m = re.search(r'<section\b[^>]*\bid="' + re.escape(section_id) + r'".*?</section>',
                  page, re.S)
    assert m, f"no section #{section_id} on the page"
    return m.group(0)


def _tile(page: str, name: str) -> str:
    """One tile of the board, `id="tile-<name>"`: a link to a page, a button
    that opens a list, or a plain block with nothing behind it."""
    m = re.search(r'<(a|button|div)\b[^>]*\bid="tile-' + re.escape(name) + r'".*?</\1>',
                  page, re.S)
    assert m, f"no tile {name!r} on the page"
    return m.group(0)


def _css(selector: str) -> str:
    """The body of one rule of the stylesheet, by its exact selector."""
    css = (pathlib.Path(__file__).resolve().parents[1]
           / "web" / "static" / "css" / "style.css").read_text()
    m = re.search(r"^" + re.escape(selector) + r" \{([^}]*)\}", css, re.M)
    assert m, f"no rule {selector!r} in style.css"
    return m.group(1)


def _sidebar(page: str) -> str:
    m = re.search(r"<aside\b.*?</aside>", page, re.S)
    assert m, "no sidebar on the page"
    return m.group(0)


def _nav_links(page: str) -> list[tuple[str, str]]:
    """(href, label) for every link in the sidebar nav, in document order."""
    nav = re.search(r"<nav\b.*?</nav>", _sidebar(page), re.S)
    assert nav, "no <nav> in the sidebar"
    return [(href, _text(inner).strip())
            for href, inner in re.findall(r'<a\b[^>]*href="([^"]+)"[^>]*>(.*?)</a>',
                                          nav.group(0), re.S)]


# --------------------------------------------------------------------------- #
# seeds
# --------------------------------------------------------------------------- #

def _item(conn, ref, *, manufacturer="IVOCLAR", md_flag=True):
    conn.execute(
        "INSERT INTO item_mirror (item_ref, name, manufacturer_raw, md_flag, "
        "catalogue, updated_at) VALUES (%s,%s,%s,%s,'LJ',now()) "
        "ON CONFLICT (item_ref) DO NOTHING",
        (ref, f"widget {ref}", manufacturer, md_flag))


def _doc(conn, *, status="staged", doc_type="DoC", validity_to=None,
         created_at=None):
    return conn.execute(
        "INSERT INTO document (type, regulation, status, content_hash, archive_url, "
        "  coverage_scope, validity_to, created_at) "
        "VALUES (%s,'MDR',%s,%s,'/a.pdf','group',%s, coalesce(%s::timestamptz, now())) "
        "RETURNING doc_id",
        (doc_type, status, f"h-today-{uuid.uuid4().hex[:12]}", validity_to, created_at),
    ).fetchone()["doc_id"]


def _link(conn, ref, doc_id, basis="ref-list", status="staged"):
    conn.execute(
        "INSERT INTO item_document (item_ref, doc_id, match_basis, status) "
        "VALUES (%s,%s,%s,%s)", (ref, doc_id, basis, status))


def _staged(conn, manufacturer: str, *, created_at: str | None = None) -> int:
    """One staged document linked to one item of `manufacturer`."""
    ref = f"TODAY-{uuid.uuid4().hex[:8]}"
    _item(conn, ref, manufacturer=manufacturer)
    doc_id = _doc(conn, created_at=created_at)
    _link(conn, ref, doc_id)
    return doc_id


def _dead_end(conn, manufacturer: str, *, label="WIDGET 5KOS") -> int:
    gid = conn.execute(
        "INSERT INTO item_group (canonical_manufacturer, label) VALUES (%s,%s) "
        "RETURNING group_id", (manufacturer, label)).fetchone()["group_id"]
    return conn.execute(
        "INSERT INTO manual_task (kind, group_id, payload, status) "
        "VALUES ('discovery-dead-end', %s, %s, 'open') RETURNING id",
        (gid, Json({"label": label, "manufacturer": manufacturer})),
    ).fetchone()["id"]


def _expiring(conn, *, days: int) -> str:
    """A production certificate `days` from today, on one device item."""
    ref = f"TODAY-EXP-{uuid.uuid4().hex[:8]}"
    _item(conn, ref)
    cert = f"TODAYCERT-{uuid.uuid4().hex[:8]}"
    doc_id = conn.execute(
        "INSERT INTO document (type, regulation, validity_from, validity_to, status, "
        "  content_hash, archive_url, coverage_scope, cert_number) VALUES "
        "('EC','MDR','2022-01-01', current_date + %s, 'production', %s, '/a.pdf', "
        "  'group', %s) RETURNING doc_id",
        (days, f"h-todayexp-{uuid.uuid4().hex[:12]}", cert),
    ).fetchone()["doc_id"]
    _link(conn, ref, doc_id, "ref-list", "production")
    return cert


def _draft(conn, *, status="draft") -> int:
    return conn.execute(
        "INSERT INTO email_draft (kind, status, subject, body, to_addrs) "
        "VALUES ('request', %s, 'Renewal', 'body', ARRAY['a@b.si']) RETURNING id",
        (status,)).fetchone()["id"]


def _dead_job(conn, *, job_type, error, key, payload=None) -> int:
    return conn.execute(
        "INSERT INTO job (type, payload, dedupe_key, status, priority, attempts, "
        "                 max_attempts, last_error, finished_at) "
        "VALUES (%s::job_type, %s, %s, 'dead', 'sweep', 5, 5, %s, now()) RETURNING id",
        (job_type, Json(payload or {}), key, error)).fetchone()["id"]


def _timeout(conn, host="slow.example") -> int:
    url = f"https://{host}/{uuid.uuid4().hex[:6]}.pdf"
    return _dead_job(conn, job_type="fetch.url", error="ConnectTimeout: timed out",
                     key=f"fetch:{url}",
                     payload={"url": url, "domain": host, "group_id": 11})


def _gone(conn, host="gone.example") -> int:
    url = f"https://{host}/{uuid.uuid4().hex[:6]}.pdf"
    return _dead_job(conn, job_type="fetch.url",
                     error=f"FetchError: unexpected status 404 for {url}",
                     key=f"fetch:{url}",
                     payload={"url": url, "domain": host, "group_id": 21})


def _developer_fault(conn) -> int:
    key = f"extract:{uuid.uuid4().hex[:8]}"
    return _dead_job(conn, job_type="extract.doc", error="KeyError: 'archive_url'",
                     key=key, payload={"content_hash": key})


# --------------------------------------------------------------------------- #
# 1. The board of tiles
# --------------------------------------------------------------------------- #

def test_the_board_links_the_four_pages_with_live_counts(client, conn):
    """Each of the four carries its count, one line and its way in."""
    for _ in range(3):
        _staged(conn, "IVOCLAR", created_at="2026-08-20 09:00+00")
    _staged(conn, "KERR", created_at="2026-09-02 09:00+00")
    for _ in range(2):
        _dead_end(conn, "DURR DENTAL")
    _dead_end(conn, "NSK")
    _expiring(conn, days=10)
    _expiring(conn, days=-20)
    _draft(conn)
    _draft(conn, status="ready")
    _draft(conn, status="sent")        # already sent: not work to do
    conn.commit()

    page = client.get("/")
    assert page.status_code == 200
    body = page.text
    assert "<h1>Today</h1>" in body

    review = _text(_tile(body, "review"))
    assert "Documents to review 4" in review
    assert "IVOCLAR 3" in review and "KERR 1" in review
    assert "Oldest since 20 Aug 2026" in review
    assert _tile(body, "review").startswith("<a ") and 'href="/staging"' in _tile(body, "review")
    assert "Start reviewing" in review

    missing = _text(_tile(body, "missing"))
    assert "Missing documents 3" in missing
    assert "DURR DENTAL 2" in missing and "NSK 1" in missing
    assert 'href="/missing"' in _tile(body, "missing")
    assert "Open the list" in missing

    expiring = _text(_tile(body, "expiring"))
    assert "Expiring certificates 2" in expiring
    assert "1 in the next 30 days" in expiring
    assert "1 lapsed in the last 180 days" in expiring
    assert 'href="/expiry"' in _tile(body, "expiring")
    assert "See which" in expiring

    drafts = _text(_tile(body, "drafts"))
    assert "Renewal emails to send 2" in drafts
    assert "send from your own mailbox" in drafts
    assert 'href="/drafts"' in _tile(body, "drafts")
    assert "Open drafts" in drafts


def test_today_renders_on_an_empty_database(client):
    """A fresh `docker compose up`: every tile at zero in its usual place, none
    of them offering an empty list, and no exception."""
    page = client.get("/")
    assert page.status_code == 200
    body = page.text
    for name in ("review", "missing", "expiring", "drafts", "links", "filed", "bc-fields"):
        tile = _tile(body, name)
        assert "tile-zero" in tile, name
        assert '<span class="today-n">0</span>' in tile, name
        assert "Show the list" not in tile, name
    assert "Nothing waiting" in _text(_tile(body, "review"))
    assert "No published links yet" in _text(_tile(body, "links"))
    assert 'id="tile-failed"' not in body
    assert "Nothing waiting" in _text(_tile(client.get("/today/printed").text, "printed"))


def test_large_counts_carry_a_thousands_separator(client, conn):
    """"1460 of 4265" is a figure an office reader has to count digits in.

    Seeded past a thousand so the assertion is about what the page printed:
    below 1,000 the separated and unseparated forms are the same string, which
    is how the status board printed "1460 of 4265" for a week under a test
    that passed.
    """
    from web.app import coverage_headline

    # generate_series rather than 1,200 round trips: this test is about
    # rendering, and the seed should not be the slow part of it.
    conn.execute(
        "INSERT INTO item_mirror (item_ref, name, manufacturer_raw, md_flag, "
        "  catalogue, updated_at) "
        "SELECT 'TODAY-BIG-' || g, 'widget ' || g, 'IVOCLAR', TRUE, 'LJ', now() "
        "FROM generate_series(1, 1200) g")
    conn.commit()

    head = coverage_headline(conn)
    assert head["total"] == 1200
    assert "1,200" in _text(_section(client.get("/").text, "today-coverage"))
    # and the board, which renders the same sentence through the same macro
    assert "1,200" in client.get("/status").text


def test_the_review_list_names_the_top_three_manufacturers_only(client, conn):
    for name, n in (("A-MFR", 4), ("B-MFR", 3), ("C-MFR", 2), ("D-MFR", 1)):
        for _ in range(n):
            _staged(conn, name)
    conn.commit()

    review = _text(_tile(client.get("/").text, "review"))
    for name in ("A-MFR", "B-MFR", "C-MFR"):
        assert name in review
    assert "D-MFR" not in review


# --------------------------------------------------------------------------- #
# 2. The failed lines
# --------------------------------------------------------------------------- #

def test_today_carries_the_three_failed_lines_with_their_buttons(client, conn):
    _timeout(conn)
    _timeout(conn, host="slower.example")
    _gone(conn)
    _developer_fault(conn)
    conn.commit()

    body = client.get("/").text
    text = _text(body)
    assert "2 supplier websites took too long to answer" in text
    assert "Try the 2 again" in text
    assert 'hx-post="/dead/retry-timeouts"' in body

    assert "1 document address no longer works" in text
    assert "Search again" in text
    assert 'hx-post="/dead/search-again"' in body

    assert "1 technical fault is waiting for the developer" in text
    assert "Nothing to do here." in text
    assert "What are they?" in text
    assert 'href="/dead"' in body


def test_failed_tasks_get_a_tile_only_when_the_office_can_press_something(client, conn):
    """Timeouts and dead addresses have a button, so they are work and get a
    tile. A technical fault is the developer's: one line under the board."""
    _developer_fault(conn)
    conn.commit()
    body = client.get("/").text
    assert 'id="tile-failed"' not in body and 'id="today-failed"' not in body
    foot = re.search(r'<footer class="today-foot">.*?</footer>', body, re.S).group(0)
    assert "1 technical fault is waiting for the developer" in _text(foot)

    _timeout(conn)
    _timeout(conn, host="slower.example")
    _gone(conn)
    conn.commit()
    body = client.get("/").text
    tile = _text(_tile(body, "failed"))
    assert "Failed tasks 3" in tile
    assert "2 websites timed out · 1 dead address" in tile
    panel = _section(body, "today-failed")
    assert "took too long to answer" in _text(panel)
    assert "technical fault" not in _text(panel)


def test_a_failed_line_whose_count_is_zero_is_not_rendered(client, conn):
    _timeout(conn)
    conn.commit()

    body = client.get("/").text
    text = _text(body)
    assert "1 supplier website took too long to answer" in text
    assert "address no longer works" not in text
    assert "addresses no longer work" not in text
    assert "waiting for the developer" not in text


def test_the_office_failed_figure_is_what_still_needs_someone(client, conn):
    """The header strip counted every dead job, 87 of them on dev. The office
    number is what `failed_counts` still counts: a dead job whose work is
    queued again is somebody's work in progress, not a task waiting."""
    from app import queue
    from web.failures import failed_counts

    jid = _timeout(conn)
    key = conn.execute("SELECT dedupe_key, payload FROM job WHERE id=%s",
                       (jid,)).fetchone()
    _timeout(conn, host="still-waiting.example")
    queue.enqueue(conn, "fetch.url", key["payload"], key["dedupe_key"],
                  priority="interactive")
    conn.commit()

    assert conn.execute(
        "SELECT count(*) AS n FROM job WHERE status='dead'").fetchone()["n"] == 2
    assert failed_counts(conn)["timeout"] == 1
    assert "1 supplier website took too long to answer" in _text(client.get("/").text)


# --------------------------------------------------------------------------- #
# 3. Coverage headline and the weekly summary
# --------------------------------------------------------------------------- #

def test_today_carries_the_coverage_headline_and_its_definition(client, conn):
    from web.app import coverage_headline

    ref = "TODAY-COV-1"
    _item(conn, ref)
    _link(conn, ref, _doc(conn, status="production"), "ref-list", "production")
    _item(conn, "TODAY-COV-2")
    _item(conn, "TODAY-COV-3", md_flag=None)
    conn.commit()

    head = coverage_headline(conn)
    assert (head["covered"], head["total"], head["unclassified"]) == (1, 2, 1)

    body = client.get("/").text
    assert (f"Declarations on file for {head['covered']} of {head['total']} "
            f"medical-device items ({head['pct']}%)") in body
    assert "Counts the items Business Central marks as medical devices." in body
    assert "Another 1 item has no device class in BC and is not counted." in body
    assert 'href="/coverage?gap=doc"' in body


def test_today_and_the_board_render_the_identical_coverage_sentence(client, conn):
    """The sentence quoted to the client cannot depend on which screen it was
    read from. It was written out twice until this slice, and the two had
    already drifted: Today printed "1,460 of 4,265" and the board "1460 of
    4265". One macro now, so this compares the rendered text, not the source.
    """
    ref = "TODAY-SAME-1"
    _item(conn, ref)
    _link(conn, ref, _doc(conn, status="production"), "ref-list", "production")
    _item(conn, "TODAY-SAME-2")
    _item(conn, "TODAY-SAME-3", md_flag=None)
    conn.commit()

    def sentence(page: str) -> str:
        m = re.search(r'<p class="metric">.*?</p>\s*<p class="hint">.*?</p>', page, re.S)
        assert m, "no coverage sentence on the page"
        return _text(m.group(0))

    today = sentence(_section(client.get("/").text, "today-coverage"))
    board = sentence(client.get("/status").text)
    assert today == board
    assert "Declarations on file for 1 of 2 medical-device items (50.0%)" in today
    assert "Another 1 item has no device class in BC and is not counted." in today


def test_today_links_the_latest_two_weekly_reports(client, tmp_path, monkeypatch):
    """A week reads as a week, not as `report-2026-W37.html`."""
    (tmp_path / "report-2026-W35.html").write_text("<h1>35</h1>")
    (tmp_path / "report-2026-W36.html").write_text("<h1>36</h1>")
    (tmp_path / "report-2026-W37.html").write_text("<h1>37</h1>")
    import web.app as wa
    cfg = wa.load_config()
    monkeypatch.setattr(
        wa, "load_config",
        lambda: cfg.__class__(**{**cfg.__dict__,
                                 "web": type(cfg.web)(**{**cfg.web.__dict__,
                                                         "reports_dir": str(tmp_path)})}))

    body = client.get("/").text
    weekly = _text(_section(body, "today-weekly"))
    assert "Week 37 (7–13 Sep)" in weekly
    assert "Week 36 (31 Aug–6 Sep)" in weekly
    assert "Week 35" not in weekly                      # two, not the whole list
    assert 'href="/reports/report-2026-W37.html"' in _section(body, "today-weekly")
    assert 'href="/reports"' in _section(body, "today-weekly")


def test_a_week_label_reads_as_a_week():
    from web.app import report_week_label as week_label

    assert week_label("report-2026-W37.html") == "Week 37 (7–13 Sep)"
    assert week_label("report-2026-W36.html") == "Week 36 (31 Aug–6 Sep)"
    # An unexpected name is passed through rather than guessed at.
    assert week_label("report-nonsense.html") == "report-nonsense"


def test_today_says_so_when_no_report_has_been_written(client):
    weekly = _text(_section(client.get("/").text, "today-weekly"))
    assert "No weekly report yet" in weekly


# --------------------------------------------------------------------------- #
# 4. The status board moved to /status
# --------------------------------------------------------------------------- #

def test_the_kpi_board_is_at_status_and_not_on_today(client, conn):
    board = client.get("/status")
    assert board.status_code == 200
    assert "KPI board" in board.text

    today = client.get("/").text
    assert "KPI board" not in today


def test_the_status_board_keeps_its_job_filter_on_status(client, conn):
    from app import queue

    queue.enqueue(conn, "backfill.scan", {}, "today-status-probe")
    conn.commit()

    board = client.get("/status?tab=jobs&type=backfill.scan").text
    assert "today-status-probe" in board
    # the filter form posts back to the board, not to Today
    assert 'action="/status"' in board
    assert 'action="/"' not in board


def test_no_template_still_points_at_the_old_board_address(client, conn):
    """Every link and form that meant "the status board" now says `/status`.

    Swept over the template directory rather than over one fetched page: the
    board was reachable from several of them, and a page nobody thought to
    fetch in a test is exactly where a stale `href="/?tab=jobs"` survives. `/`
    is Today now, so only the logo and the menu's own entry may point at it,
    and nothing may submit a form there.
    """
    import web.app

    root = pathlib.Path(web.app.__file__).resolve().parent / "templates"
    # error.html joins them deliberately (slice P7a): its whole job is to put
    # the way back on screen, and the way back is Today.
    allowed = {("base.html", "href"), ("_pulse.html", "href"),
               ("error.html", "href")}
    offenders = []
    for f in sorted(root.glob("*.html")):
        for attr, href in re.findall(r'(href|action)="(/(?:\?[^"]*)?)"', f.read_text()):
            if href == "/" and (f.name, attr) in allowed:
                continue
            offenders.append(f"{f.name}: {attr}=\"{href}\"")
    assert not offenders, offenders

    # and the one page that linked to it by name says so in words
    from app import queue
    jid = queue.enqueue(conn, "backfill.scan", {}, "today-link-probe")
    conn.commit()
    detail = client.get(f"/jobs/{jid}").text
    assert 'href="/status"' in detail
    assert "back to System status" in _text(detail)


def test_the_renewal_count_is_on_the_page_it_links_to(client, conn):
    """A menu number a person cannot find after clicking it is a number they
    have to take on trust. `/drafts` leads with the same figure, from the same
    helper: `draft` + `ready`, never the grand total, which counts archived
    drafts nobody is going to send."""
    from web.app import _drafts_waiting, _menu_counts

    _draft(conn)
    _draft(conn, status="ready")
    _draft(conn, status="sent")
    _draft(conn, status="cancelled")
    conn.commit()

    assert _drafts_waiting(conn) == 2
    assert _menu_counts(conn)["drafts"] == 2

    board = _text(client.get("/drafts").text)
    assert "2 renewal emails to send" in board
    assert "4" in board                      # the four per-status tiles remain
    assert "2" in _text(_tile(client.get("/").text, "drafts"))


def test_one_renewal_email_reads_as_one(client, conn):
    _draft(conn)
    conn.commit()
    assert "1 renewal email to send" in _text(client.get("/drafts").text)


# --------------------------------------------------------------------------- #
# 5. The office menu (§ 7)
# --------------------------------------------------------------------------- #

#: The menu table of spec § 7, in order: three office groups (12), the
#: operator block (9), Help (2).
MENU = [
    ("/", "Today"),
    ("/staging", "Review"),
    ("/missing", "Missing documents"),
    ("/expiry", "Expiring"),
    ("/drafts", "Renewal emails"),
    ("/items", "Items"),
    ("/documents", "Documents"),
    ("/manufacturers", "Manufacturers"),
    ("/manufacturers/eudamed", "EUDAMED checks"),
    ("/emails", "Emails received"),
    ("/upload", "Upload a document"),
    ("/import", "Import from Business Central"),
    ("/status", "System status"),
    ("/dead", "Failed tasks"),
    ("/pipeline", "Queues & health"),
    ("/playbooks", "Playbooks"),
    ("/data-quality", "Data quality"),
    ("/audit", "Decisions log"),
    ("/scheduler", "Scheduler"),
    ("/bc-push", "Business Central push"),
    ("/api-reference", "API"),
    ("/guide/en", "Guide"),
    ("/guide/sl", "Priročnik"),
]


def test_the_menu_is_the_spec_table_in_order(client):
    links = _nav_links(client.get("/items").text)
    assert [href for href, _ in links] == [href for href, _ in MENU]
    for (href, label), (_, want) in zip(links, MENU):
        assert label.startswith(want), (href, label, want)


def test_the_menu_names_its_three_office_groups(client):
    nav = _text(_sidebar(client.get("/items").text))
    for label in ("Your work", "Records", "Add"):
        assert label in nav


def test_the_operator_group_is_one_collapsed_block_at_the_bottom(client):
    sidebar = _sidebar(client.get("/items").text)
    m = re.search(r"<details\b[^>]*>(.*?)</details>", sidebar, re.S)
    assert m, "the operator group is not a <details>"
    assert "open" not in m.group(0).split(">")[0], "the operator group starts expanded"
    inside = m.group(1)
    for href, _ in MENU[12:21]:
        assert f'href="{href}"' in inside, href
    for href, _ in MENU[:12] + MENU[21:]:
        assert f'href="{href}"' not in inside, href


def test_the_operator_group_is_hidden_from_an_office_login(client, tmp_path):
    """`is_operator` decides only what the menu shows. The pages stay
    reachable by URL (D3); a later slice adds the server-side refusals."""
    cfg = Web(api_database_url=API_TEST_URL, imports_dir=str(tmp_path),
              require_authenticated_user=True, operator_users=("ops",))
    app = TestClient(create_app(cfg))

    office = app.get("/items", headers={"X-Forwarded-User": "mojca"}).text
    assert 'href="/scheduler"' not in _sidebar(office)
    assert 'href="/guide/en"' in _sidebar(office)       # Help is for everyone
    operator = app.get("/items", headers={"X-Forwarded-User": "ops"}).text
    assert 'href="/scheduler"' in _sidebar(operator)


def test_the_logo_goes_to_today(client):
    brand = re.search(r'<a class="brand"[^>]*href="([^"]+)"', client.get("/items").text)
    assert brand and brand.group(1) == "/"


# --------------------------------------------------------------------------- #
# 6. Pages that left the menu stay reachable
# --------------------------------------------------------------------------- #

def test_coverage_and_discovery_are_reachable_from_items(client):
    page = client.get("/items").text
    row = re.search(r'<nav class="link-row".*?</nav>', page, re.S)
    assert row, "no link row on Items"
    assert 'href="/coverage"' in row.group(0)
    assert 'href="/discovery"' in row.group(0)
    text = _text(row.group(0))
    assert "All items" in text
    assert "Without a declaration" in text
    assert "Never searched" in text


def test_the_eudamed_queues_are_reachable_from_the_eudamed_page(client):
    page = client.get("/manufacturers/eudamed").text
    assert 'href="/manufacturers/srn-queue"' in page
    assert 'href="/manufacturers/sweep-due"' in page


def test_onboarding_is_reachable_from_playbooks(client):
    assert 'href="/onboarding"' in client.get("/playbooks").text


def test_the_weekly_reports_are_reachable_from_today(client):
    assert 'href="/reports"' in client.get("/").text


# --------------------------------------------------------------------------- #
# 7. The menu counts and the health line
# --------------------------------------------------------------------------- #

def test_the_top_pulse_strip_is_gone(client):
    page = client.get("/items").text
    assert 'class="pulse"' not in page
    assert "pulse-item" not in page
    assert 'aria-label="Queue pulse"' not in page


def test_the_menu_counts_come_from_the_pulse_endpoint(client, conn):
    _staged(conn, "IVOCLAR")
    _dead_end(conn, "NSK")
    _expiring(conn, days=10)
    _draft(conn)
    conn.commit()

    page = client.get("/items").text
    assert 'hx-get="/_pulse"' in page

    fragment = client.get("/_pulse")
    assert fragment.status_code == 200
    assert "<html" not in fragment.text          # a fragment, not a page
    counts = {href: m.group(1)
              for href, inner in re.findall(
                  r'<a\b[^>]*href="([^"]+)"[^>]*>(.*?)</a>', fragment.text, re.S)
              if (m := re.search(r'<span class="nav-n">(\d+)</span>', inner))}
    assert counts["/staging"] == "1"
    assert counts["/missing"] == "1"
    assert counts["/expiry"] == "1"
    assert counts["/drafts"] == "1"


def test_the_menu_shows_a_dash_until_the_counts_load(client):
    """With JS off (or before the first swap) the menu is still the menu: the
    counts read as not-loaded rather than as a silent zero."""
    nav = _sidebar(client.get("/items").text)
    assert 'href="/staging"' in nav
    assert "&ndash;" in nav or "–" in nav


def test_the_health_line_says_the_system_is_working(client):
    line = _text(client.get("/_pulse").text)
    assert "System working" in line


def test_the_health_line_names_website_timeouts(client, conn):
    _timeout(conn)
    _timeout(conn, host="slower.example")
    conn.commit()

    fragment = client.get("/_pulse").text
    assert "2 websites timed out" in _text(fragment)
    assert 'href="/dead"' in fragment


def test_the_health_line_is_quiet_when_no_website_timed_out(client, conn):
    _developer_fault(conn)
    conn.commit()

    assert "timed out" not in _text(client.get("/_pulse").text)


def test_the_health_line_reports_a_service_that_is_not_running(client, conn):
    """Rule 8: one line for the office. A worker that has stopped beating is
    not "System working"."""
    conn.execute(
        "INSERT INTO service_heartbeat (service, instance, last_seen) "
        "VALUES ('worker','w1', now() - interval '10 minutes') "
        "ON CONFLICT (service, instance) DO UPDATE SET last_seen = EXCLUDED.last_seen")
    conn.commit()

    line = _text(client.get("/_pulse").text)
    assert "System working" not in line
    assert "worker" in line


# --------------------------------------------------------------------------- #
# 8. Today is a producer page like every other
# --------------------------------------------------------------------------- #

def test_today_writes_nothing(client, conn):
    before = conn.execute("SELECT count(*) AS n FROM job").fetchone()["n"]
    client.get("/")
    assert conn.execute("SELECT count(*) AS n FROM job").fetchone()["n"] == before


def test_try_the_timeouts_again_from_today_queues_the_same_work(client, conn):
    """The button posts to the route `/dead` owns, so one implementation
    decides what is retried."""
    _timeout(conn)
    conn.commit()

    resp = client.post("/dead/retry-timeouts")
    assert resp.status_code == 200
    assert "Trying the 1 again" in resp.text
    assert conn.execute(
        "SELECT count(*) AS n FROM job WHERE type='fetch.url' AND status='pending'"
    ).fetchone()["n"] == 1


def test_the_oldest_waiting_date_is_a_date_a_person_reads(client, conn):
    _staged(conn, "IVOCLAR", created_at="2026-08-03 07:30+00")
    conn.commit()

    review = _text(_tile(client.get("/").text, "review"))
    assert "3 Aug 2026" in review
    assert "2026-08-03" not in review


def test_expiring_states_both_windows(client, conn):
    """D7: every expiring figure states its window."""
    _expiring(conn, days=5)
    conn.commit()

    expiring = _text(_tile(client.get("/").text, "expiring"))
    assert "next 30 days" in expiring
    assert "last 180 days" in expiring


def test_the_expiring_figure_agrees_with_the_expiry_board(client, conn):
    _expiring(conn, days=10)
    _expiring(conn, days=-20)
    _expiring(conn, days=-300)          # long expired: neither window
    conn.commit()

    from web.app import _expiring_counts
    counts = _expiring_counts(conn)
    assert (counts["soon"], counts["recent"]) == (1, 1)

    board = client.get("/expiry").text
    assert "Expiring in the next 30 days (1)" in board
    assert "Expired in the last 180 days (1)" in board


def test_today_is_reachable_when_the_reports_directory_is_missing(client, monkeypatch):
    """A machine told nowhere to write reports still renders Today."""
    import web.app as wa
    cfg = wa.load_config()
    monkeypatch.setattr(
        wa, "load_config",
        lambda: cfg.__class__(**{**cfg.__dict__,
                                 "web": type(cfg.web)(**{**cfg.web.__dict__,
                                                         "reports_dir": "/nope/not/here"})}))
    assert client.get("/").status_code == 200


def test_the_day_the_page_is_read_is_not_baked_into_it(client, conn):
    """The lists are live: a document staged today is on it today."""
    _staged(conn, "IVOCLAR", created_at=str(date.today() - timedelta(days=1)))
    conn.commit()

    review = _text(_tile(client.get("/").text, "review"))
    assert "1" in review


def _one_of_each(conn) -> None:
    """A row on every list that opens under the board."""
    _maker(conn, "ACMECO", "901")
    _maker(conn, "OTHERCO", "902")
    _item(conn, "541430", manufacturer="902")
    _item(conn, "541440", manufacturer="901")
    _item(conn, "541450", manufacturer="901")
    _link(conn, "541430", _published(conn, "ACMECO"), status="production")
    _prints(conn, _published(conn, "ACMECO"), ["541440"])
    _filed(conn, "ACMECO", ["541450"])
    _timeout(conn)
    conn.commit()


def test_a_tile_links_to_its_page_or_opens_its_list(client, conn):
    """Denis, 2026-09-14: the way into a page is a link, a button means the
    press does something here. A tile whose list is on this page opens and
    closes it, so it is a button that says so (`aria-expanded`), and it posts
    nothing. Only Failed tasks' two retries write."""
    _one_of_each(conn)
    _gone(conn)
    conn.commit()
    body = client.get("/").text

    for name in ("review", "missing", "expiring", "drafts"):
        tile = _tile(body, name)
        assert tile.startswith("<a ") and "aria-expanded" not in tile, name
    for name, tile in [(n, _tile(body, n)) for n in ("links", "filed", "failed")] + [
            ("printed", _tile(client.get("/today/printed").text, "printed"))]:
        opening = tile.split(">")[0]
        assert opening.startswith("<button ") and 'type="button"' in opening, name
        assert f'data-list="{name}"' in opening and 'aria-expanded="false"' in opening, name
        assert f'aria-controls="today-{name}"' in opening, name
        assert "hx-" not in tile and "Show the list" in tile, name

    failed = _section(body, "today-failed")
    assert failed.count("hx-post=") == 2
    assert failed.count('<button type="submit"') == 2, "the two retries stay buttons"


def test_the_script_loads_in_the_head_so_a_boosted_page_never_runs_it_twice(client):
    """`today.js` listens on document. In the body it would run again each time
    htmx swaps the page back in (Send now, then Back), and with two listeners
    every click opens a list and closes it at once (seen in the browser,
    2026-12-15)."""
    html = client.get("/").text
    head, body = html.split("</head>", 1)
    assert "today.js" in head
    assert "today.js" not in body


def test_a_list_stays_folded_until_the_address_names_it(client, conn):
    """Opening a tile writes its name into the address (`today.js`), so Back
    from a document, and a reload, come back to the list that was open."""
    _one_of_each(conn)

    body = client.get("/").text
    for name in ("links", "filed", "failed"):
        assert " hidden" in _section(body, f"today-{name}").split(">")[0], name

    body = client.get("/?open=filed").text
    assert " hidden" not in _section(body, "today-filed").split(">")[0]
    assert 'aria-expanded="true"' in _tile(body, "filed")
    for name in ("links", "failed"):
        assert " hidden" in _section(body, f"today-{name}").split(">")[0], name
        assert 'aria-expanded="false"' in _tile(body, name), name


def test_the_slow_list_opens_too_when_the_address_names_it(client, conn):
    """Printed, not linked arrives after the page, which passes the name on."""
    _one_of_each(conn)

    assert 'hx-get="/today/printed"' in _tile(client.get("/").text, "printed")
    assert 'hx-get="/today/printed?open=printed"' in _tile(
        client.get("/?open=printed").text, "printed")
    late = client.get("/today/printed?open=printed").text
    assert 'aria-expanded="true"' in _tile(late, "printed")
    assert " hidden" not in _section(late, "today-printed").split(">")[0]


def test_an_address_naming_no_list_opens_nothing(client, conn):
    _one_of_each(conn)
    for value in ("nonsense", "review", '"><script>alert(1)</script>'):
        resp = client.get("/", params={"open": value})
        assert resp.status_code == 200
        assert 'aria-expanded="true"' not in resp.text
        assert "alert(1)" not in resp.text


def test_the_lists_follow_the_board_and_the_board_fits_the_window(client, conn):
    """Four columns, two on a narrow window, and every list after the whole
    board, so an open one never pushes a tile away."""
    _one_of_each(conn)
    body = client.get("/").text

    board = re.search(r'<div class="today-board">(.*?)\n</div>', body, re.S)
    assert board, "the tiles need one grid container"
    order = re.findall(r'id="tile-([a-z-]+)"', board.group(1))
    assert order == ["review", "missing", "expiring", "drafts", "links", "printed",
                     "filed", "bc-fields", "failed"]
    assert "<section" not in board.group(1)
    for name in ("today-links", "today-printed", "today-filed", "today-failed",
                 "today-coverage", "today-weekly"):
        assert body.index(f'id="{name}"') > board.end(), name

    assert "repeat(4, minmax(0, 1fr))" in _css(".today-board")
    css = (pathlib.Path(__file__).resolve().parents[1]
           / "web" / "static" / "css" / "style.css").read_text()
    assert re.search(r"@media \(max-width: 900px\) \{\s*\.today-board \{ "
                     r"grid-template-columns: repeat\(2, minmax\(0, 1fr\)\); \}", css)


def test_a_tile_is_a_card_with_the_shared_padding():
    """A tile is `.card.tile`, not `.tile`: `.card` and `button` are declared
    further down the sheet and would win at equal specificity, the mistake that
    once shipped and left the page looking unchanged on dev."""
    rule = _css(".card.tile")
    assert "margin: 0" in rule
    assert "padding: var(--pad-card)" in rule       # `button` sets its own


def test_the_type_scale_is_the_only_source_of_size():
    """One scale, added 2026-09-15.

    Before it the sheet carried ten distinct font sizes -- 10, 11, 12, 13, 14,
    15, 16, 20, 21 and 22px -- five radii and about twenty-four padding pairs.
    None of that was a scale; it was what each screen happened to need on the
    day it was written, and it is why the app read as three different products.

    A raw px font size outside `:root` is how that came back the last time, so
    it fails here rather than in someone's eye six weeks later."""
    css = (pathlib.Path(__file__).resolve().parents[1]
           / "web" / "static" / "css" / "style.css").read_text()

    root = re.search(r":root \{(.*?)\n\}", css, re.S)
    assert root, "the token block is the thing this test is about"
    after = css[root.end():]

    raw = re.findall(r"font-size: *([0-9.]+(?:px|em|rem))", after)
    assert raw == [], (
        "a size outside the scale: use one of --fs-title, --fs-figure, "
        "--fs-section, --fs-body, --fs-meta, --fs-micro, --fs-label -- got "
        + ", ".join(sorted(set(raw))))

    # every token the sheet reaches for must actually be declared somewhere:
    # `--review-gutter` is deliberately scoped to the Review panel rather than
    # global, so this looks at the whole sheet, not just the root block
    declared = set(re.findall(r"(--[a-z0-9-]+): *[^;]", css))
    used = set(re.findall(r"var\((--[a-z0-9-]+)\)", after))
    assert used <= declared, (
        "a rule reads a token nothing declares: "
        + ", ".join(sorted(used - declared)))


# --------------------------------------------------------------------------- #
# Link checks (2026-11-12): every published link against Business Central
# --------------------------------------------------------------------------- #

def _maker(conn, canonical: str, code: str) -> None:
    """A manufacturer entity and the BC code its items carry."""
    conn.execute("INSERT INTO manufacturer (canonical_name) VALUES (%s) "
                 "ON CONFLICT DO NOTHING", (canonical,))
    conn.execute("INSERT INTO manufacturer_alias (raw_name, canonical_name, source) "
                 "VALUES (%s,%s,'vendor-master') ON CONFLICT DO NOTHING", (code, canonical))


def _published(conn, canonical: str | None, doc_type: str = "DoC") -> int:
    doc_id = _doc(conn, status="production", doc_type=doc_type)
    conn.execute("UPDATE document SET canonical_manufacturer=%s WHERE doc_id=%s",
                 (canonical, doc_id))
    return doc_id


def _links(client) -> str:
    """The Links to check list, markup and all."""
    return _section(client.get("/").text, "today-links")


def _printed(client) -> str:
    """The Printed, not linked list, which Today asks for after the page."""
    return _section(client.get("/today/printed").text, "today-printed")


def _prints(conn, doc_id: int, refs: list[str]) -> None:
    """The item numbers extraction read on the document (`ref_list`)."""
    conn.execute(
        "INSERT INTO evidence (doc_id, field, value, archive_url, page, verbatim, tier, "
        "  confidence, extracted_at) VALUES (%s,'ref_list',%s,'/a.pdf',1,'refs','T1',0.9,now())",
        (doc_id, json.dumps(refs)))


def _dated(conn, doc_id: int, issued: str, regulation: str = "MDR") -> None:
    conn.execute("UPDATE document SET validity_from=%s, regulation=%s WHERE doc_id=%s",
                 (issued, regulation, doc_id))


def test_links_to_check_says_every_published_link_matches(client, conn):
    _maker(conn, "ACMECO", "901")
    _item(conn, "LC-1", manufacturer="901")
    _item(conn, "LC-2", manufacturer="901")
    doc_id = _published(conn, "ACMECO")
    _link(conn, "LC-1", doc_id, status="production")
    _link(conn, "LC-2", doc_id, status="production")
    conn.commit()

    body = client.get("/").text
    tile = _text(_tile(body, "links"))
    assert "Links to check 0" in tile
    assert "All 2 published links match their manufacturer" in tile
    assert 'id="today-links"' not in body


def test_links_to_check_names_a_link_to_another_manufacturers_item(client, conn):
    _maker(conn, "ACMECO", "901")
    _maker(conn, "OTHERCO", "902")
    _item(conn, "LC-OK", manufacturer="901")
    _item(conn, "LC-X1", manufacturer="902")
    _item(conn, "LC-X2", manufacturer="902")
    doc_id = _published(conn, "ACMECO", doc_type="EC")
    for ref in ("LC-OK", "LC-X1", "LC-X2"):
        _link(conn, ref, doc_id, status="production")
    conn.commit()

    tile = _text(_tile(client.get("/").text, "links"))
    assert "Links to check 2" in tile and "2 wrong maker" in tile
    assert "no maker" not in tile.replace("wrong maker", "")
    section = _links(client)
    assert (f"Doc {doc_id} EC certificate ACMECO 2 linked items belong to OTHERCO "
            "in Business Central") in _text(section)
    assert f'href="/documents/{doc_id}"' in section
    assert "use Remove on the wrong item" in _text(section)


def test_links_to_check_names_a_published_link_with_no_confirmed_manufacturer(client, conn):
    _item(conn, "LC-N1", manufacturer="903")
    doc_id = _published(conn, None)
    _link(conn, "LC-N1", doc_id, status="production")
    conn.commit()

    assert "1 no maker" in _text(_tile(client.get("/").text, "links"))
    assert (f"Doc {doc_id} Declaration of Conformity not confirmed 1 item is linked, but the "
            "document has no confirmed manufacturer") in _text(_links(client))


def test_links_to_check_ignores_what_is_not_published(client, conn):
    # A staged link, or any link under a staged document, is Review's business:
    # nothing published asserts it yet.
    _maker(conn, "ACMECO", "901")
    _maker(conn, "OTHERCO", "902")
    _item(conn, "LC-S1", manufacturer="902")
    published = _published(conn, "ACMECO")
    _link(conn, "LC-S1", published, status="staged")
    staged = _doc(conn, status="staged")
    conn.execute("UPDATE document SET canonical_manufacturer='ACMECO' WHERE doc_id=%s", (staged,))
    _link(conn, "LC-S1", staged, status="production")
    conn.commit()

    tile = _text(_tile(client.get("/").text, "links"))
    assert "Links to check 0" in tile and "No published links yet" in tile


def test_links_to_check_folds_the_documents_after_twelve(client, conn):
    _item(conn, "LC-F", manufacturer="903")
    for _ in range(14):
        _link(conn, "LC-F", _published(conn, None), status="production")
    conn.commit()

    shown, folded = _links(client).split("<details", 1)
    assert shown.count('href="/documents/') == 12
    assert folded.count('href="/documents/') == 2
    assert "See all 14 documents" in _text(folded)


def test_link_check_accepts_listing_brand_items(client, conn, monkeypatch):
    """A Woodpecker document linked to Komet's ENFILL is not a crossing: Komet
    lists WOODPECKER as a subcontractor (spec 2026-11-13 § 4.6)."""
    from app import subcontractors
    from app.playbooks import Playbook
    monkeypatch.setattr(subcontractors, "_loaded", lambda playbooks: (
        Playbook(slug="kometco", manufacturer="KOMETCO", subcontractors=("WOODCO",)),))
    _maker(conn, "KOMETCO", "977")
    _maker(conn, "WOODCO", "930")
    _item(conn, "LC-ENFILL", manufacturer="977")
    doc_id = _published(conn, "WOODCO")
    _link(conn, "LC-ENFILL", doc_id, status="production")
    conn.commit()
    tile = _text(_tile(client.get("/").text, "links"))
    assert "Links to check 0" in tile
    assert "All 1 published link matches its manufacturer" in tile


# --------------------------------------------------------------------------- #
# Printed, not linked, with Newer document, not linked at its top
# (2026-12-14, web/unlinked_items.py, spec 2026-12-14-link-recheck § 5.1)
# --------------------------------------------------------------------------- #

def test_printed_not_linked_loads_after_the_page(client, conn):
    """It takes 274-406 ms on the server, so the page does not wait for it: the
    tile asks for itself and the answer brings its list along, out of band."""
    _one_of_each(conn)

    body = client.get("/").text
    tile = _tile(body, "printed")
    assert 'hx-get="/today/printed"' in tile and 'hx-trigger="load"' in tile
    assert 'hx-swap="outerHTML"' in tile
    assert "Printed, not linked" in _text(tile) and "Checking" in _text(tile)
    assert "<button" not in tile                       # nothing to open yet
    assert _text(_section(body, "today-printed")).strip() == ""

    late = client.get("/today/printed").text
    assert "Printed, not linked 1" in _text(_tile(late, "printed"))
    assert 'hx-swap-oob="true"' in _section(late, "today-printed").split(">")[0]


def test_a_failed_load_says_so_instead_of_checking_forever(client, conn):
    """htmx swaps no 5xx and a dropped connection swaps nothing, so the page's
    own handler (`explain` in base.html) writes the failure into a lazily
    loaded element it recognises by `data-lazy`, on the line marked
    `data-lazy-status`. Without both, the tile reads "Checking…" for good."""
    page = client.get("/").text
    tile = _tile(page, "printed")
    assert re.search(r"<div\b[^>]*\bdata-lazy\b", tile)
    assert re.search(r'<span\b[^>]*\bdata-lazy-status\b[^>]*>Checking', tile)
    assert 'hasAttribute("data-lazy")' in page
    assert '[data-lazy-status]' in page


def test_printed_not_linked_lists_a_document_and_the_item_it_prints(client, conn):
    _maker(conn, "ACMECO", "901")
    _item(conn, "541440", manufacturer="901")
    _item(conn, "UP-1249", manufacturer="901")
    doc_id = _published(conn, "ACMECO", doc_type="EC")
    _prints(conn, doc_id, ["1249", "541440"])
    conn.commit()

    late = client.get("/today/printed").text
    tile = _text(_tile(late, "printed"))
    assert "Printed, not linked 2" in tile and "Items, on 1 published document" in tile

    section = _section(late, "today-printed")
    panel = _text(section)
    assert "2 items on 1 document" in panel
    assert "Same number in Business Central · 1" in panel
    assert "Number differs by a prefix · 1" in panel
    # the same table as Filed, but maybe ours: strongest match first, "+1 more"
    assert (f"Same number Doc {doc_id} EC certificate ACMECO 541440 541440 widget 541440 "
            "+1 more") in panel
    assert f'href="/documents/{doc_id}"' in section
    assert "Add items this document covers… : the picker lists these numbers first" in panel
    assert "Newer document, not linked" not in panel


def test_printed_not_linked_says_how_many_items_are_already_covered(client, conn):
    _maker(conn, "ACMECO", "901")
    for ref in ("541440", "541441"):
        _item(conn, ref, manufacturer="901")
    _link(conn, "541440", _published(conn, "ACMECO"), status="production")
    _prints(conn, _published(conn, "ACMECO"), ["541440", "541441"])
    conn.commit()

    assert "+1 more · 1 of 2 already covered" in _text(_printed(client))


def test_a_newer_document_leads_the_printed_list(client, conn):
    _maker(conn, "ACMECO", "901")
    _item(conn, "541440", manufacturer="901")
    old = _published(conn, "ACMECO")
    _dated(conn, old, "2020-01-01", "MDD")
    _link(conn, "541440", old, status="production")
    new = _published(conn, "ACMECO")
    _dated(conn, new, "2024-01-01")
    _prints(conn, new, ["541440"])
    conn.commit()

    late = client.get("/today/printed").text
    tile = _text(_tile(late, "printed"))
    assert "Printed, not linked 1" in tile and "1 on a newer document" in tile
    section = _section(late, "today-printed")
    panel = _text(section)
    assert "Newer document, not linked" in panel
    assert "1 item is printed on a newer document than its current one, but not linked to it" in panel
    assert f"Doc {new} (ACMECO, Declaration of Conformity, MDR, 1 Jan 2024) prints 541440 widget 541440" in panel
    assert f"Current: Doc {old} , MDD, 1 Jan 2020" in panel
    assert f'href="/documents/{old}"' in section
    assert "<table" not in section                    # nothing else is printed


def test_the_printed_number_counts_both_parts(client, conn):
    _maker(conn, "ACMECO", "901")
    _item(conn, "541440", manufacturer="901")
    _item(conn, "541450", manufacturer="901")
    _prints(conn, _published(conn, "ACMECO"), ["541440"])
    old = _published(conn, "ACMECO")
    _dated(conn, old, "2020-01-01", "MDD")
    _link(conn, "541450", old, status="production")
    newer = _published(conn, "ACMECO")
    _dated(conn, newer, "2024-01-01")
    _prints(conn, newer, ["541450"])
    conn.commit()

    late = client.get("/today/printed").text
    tile = _text(_tile(late, "printed"))
    assert "Printed, not linked 2" in tile
    assert "Items, on 2 published documents · 1 on a newer document" in tile
    panel = _text(_section(late, "today-printed"))
    assert panel.index("Newer document, not linked") < panel.index("Same number in Business Central")


def test_printed_not_linked_with_nothing_to_show_offers_no_list(client, conn):
    _maker(conn, "ACMECO", "901")
    _item(conn, "541440", manufacturer="901")
    doc_id = _published(conn, "ACMECO")
    _link(conn, "541440", doc_id, status="production")
    _prints(conn, doc_id, ["541440"])
    conn.commit()

    late = client.get("/today/printed").text
    tile = _tile(late, "printed")
    assert tile.startswith("<div ") and "tile-zero" in tile
    assert "Nothing waiting" in _text(tile)
    assert "today-printed" not in late


def test_printed_not_linked_folds_the_documents_after_twelve(client, conn):
    _maker(conn, "ACMECO", "901")
    for i in range(14):
        ref = f"54144{i:02d}"
        _item(conn, ref, manufacturer="901")
        _prints(conn, _published(conn, "ACMECO"), [ref])
    conn.commit()

    shown, folded = _printed(client).split("<details", 1)
    assert shown.count('href="/documents/') == 12
    assert folded.count('href="/documents/') == 2
    assert "See all 14 documents" in _text(folded)


# --------------------------------------------------------------------------- #
# Filed, but maybe ours (2026-11-13, web/filed_matches.py)
# --------------------------------------------------------------------------- #

def _filed(conn, canonical: str, refs: list[str], doc_type: str = "DoC",
           issued: str | None = "2024-01-01") -> int:
    doc_id = _doc(conn, status="filed", doc_type=doc_type)
    conn.execute("UPDATE document SET canonical_manufacturer=%s, validity_from=%s "
                 "WHERE doc_id=%s", (canonical, issued, doc_id))
    conn.execute(
        "INSERT INTO evidence (doc_id, field, value, archive_url, page, verbatim, tier, "
        "  confidence, extracted_at) VALUES (%s,'ref_list',%s,'/a.pdf',1,'refs','T1',0.9,now())",
        (doc_id, __import__("json").dumps(refs)))
    return doc_id


def test_the_filed_list_is_not_there_when_nothing_matches(client, conn):
    _maker(conn, "ACMECO", "901")
    _item(conn, "FM-1", manufacturer="901")
    _filed(conn, "ACMECO", ["NOTHING-LIKE-IT"])
    conn.commit()

    body = client.get("/").text
    assert 'id="today-filed"' not in body
    tile = _tile(body, "filed")
    assert tile.startswith("<div ") and "Nothing waiting" in _text(tile)


def test_the_filed_card_names_each_document_its_label_and_the_item(client, conn):
    _maker(conn, "ACMECO", "901")
    _item(conn, "6050541", manufacturer="901")
    _item(conn, "60620110", manufacturer="901")
    _item(conn, "529397", manufacturer="901")
    prefix = _filed(conn, "ACMECO", ["0541"])
    exact = _filed(conn, "ACMECO", ["606.20.110"], doc_type="EC")
    zeros = _filed(conn, "ACMECO", ["000529397"])
    conn.commit()

    page = client.get("/").text
    section = _section(page, "today-filed")
    card = _text(section)
    assert "Filed, but maybe ours 3" in _text(_tile(page, "filed"))
    assert "Filed, but maybe ours 3 documents" in card
    assert "Same number in Business Central · 1" in card
    assert "Number differs by a prefix · 1" in card
    assert "Number differs by leading zeros · 1" in card
    # in the key's order (same number, prefix, leading zeros), each row naming
    # its kind, what is printed and the item
    order = [card.index(f"Doc {d} ") for d in (exact, prefix, zeros)]
    assert order == sorted(order)
    assert f"Same number Doc {exact} EC certificate ACMECO 606.20.110 60620110 widget 60620110" in card
    # a declaration is not named: nearly every filed document is one
    # (the reader's text puts a space where the bold part starts: 605|0541)
    assert f"Prefix Doc {prefix} ACMECO 0541 605 0541 widget 6050541" in card
    # the part of each number that matched, in bold
    assert '<span class="match-num"><strong>606.20.110</strong></span>' in section
    assert '<span class="match-num">605<strong>0541</strong></span>' in section
    assert '<span class="match-num">000<strong>529397</strong></span>' in section
    assert 'class="match-chip match-zeros"' in section
    for d in (exact, zeros, prefix):
        assert f'href="/documents/{d}"' in section
    assert "See all" not in card


def test_the_filed_card_suggests_a_number_with_a_suffix(client, conn):
    _maker(conn, "ACMECO", "901")
    for ref in ("135.113", "135.114", "135.115"):
        _item(conn, ref, manufacturer="901")
    open_doc = _filed(conn, "ACMECO", ["135.115-ET"])
    part = _filed(conn, "ACMECO", ["135.114-ET", "135.115-ET"])
    covered = _filed(conn, "ACMECO", ["135.113-ET", "135.114-ET"])
    published = _doc(conn, status="production")
    for ref in ("135.113", "135.114"):
        conn.execute("INSERT INTO item_document (item_ref, doc_id, match_basis, status) "
                     "VALUES (%s, %s, 'ref-item', 'production')", (ref, published))
    conn.commit()

    section = _section(client.get("/").text, "today-filed")
    card = _text(section)
    assert "Number differs by a suffix · 3" in card
    assert 'class="match-chip match-suffix"' in section
    assert '<span class="match-num"><strong>135.115</strong>-ET</span>' in section
    rows = {d: _text(re.search(rf"<tr>(?:(?!</tr>).)*/documents/{d}\".*?</tr>", section, re.S).group(0))
            for d in (open_doc, part, covered)}
    assert "covered" not in rows[open_doc]
    assert "1 of 2 already covered" in rows[part]
    assert "all 2 already covered" in rows[covered]


def test_the_filed_card_folds_the_rows_after_twelve(client, conn):
    _maker(conn, "ACMECO", "901")
    for n in range(14):
        _item(conn, f"7420{n:02d}", manufacturer="901")
        _filed(conn, "ACMECO", [f"7420{n:02d}"])
    conn.commit()

    section = _section(client.get("/").text, "today-filed")
    shown, folded = section.split("<details", 1)
    assert shown.count('href="/documents/') == 12
    assert folded.count('href="/documents/') == 2
    assert "See all 14" in _text(folded)


def test_the_filed_card_says_when_a_document_has_no_issue_date(client, conn):
    _maker(conn, "ACMECO", "901")
    _item(conn, "742011", manufacturer="901")
    _item(conn, "742012", manufacturer="901")
    undated = _filed(conn, "ACMECO", ["742011"], issued=None)
    dated = _filed(conn, "ACMECO", ["742012"])
    conn.commit()

    card = _text(_section(client.get("/").text, "today-filed"))
    assert f"Doc {undated} no issue date" in card
    assert f"Doc {dated} no issue date" not in card
