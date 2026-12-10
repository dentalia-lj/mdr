"""Supplier folder(s) a document was imported from, read via fetch_log."""

from app.import_folders import (
    folder_of,
    folders_for_docs,
    manufacturers_for_folder,
    normalize_folder,
)


def _doc(conn, h):
    return conn.execute(
        "INSERT INTO document (type, regulation, status, content_hash, archive_url, "
        "coverage_scope) VALUES ('DoC','MDR','staged',%s,'/archive/x.pdf','group') "
        "RETURNING doc_id",
        (h,),
    ).fetchone()["doc_id"]


def _fetch(conn, url, h):
    conn.execute(
        "INSERT INTO fetch_log (url_normalized, content_hash, source) "
        "VALUES (%s,%s,'backfill')",
        (url, h),
    )


def test_folder_of_reads_the_first_segment_after_either_prefix():
    assert folder_of("/imports/dentalia-web/SANOLABOR/DOC/x.pdf") == "SANOLABOR"
    assert folder_of("/imports/dentalia-sftp/KERR/a/b.pdf") == "KERR"
    assert folder_of("upload:c67fd37a") is None
    assert folder_of("https://example.com/a.pdf") is None


def test_folder_of_is_none_when_nothing_follows_the_prefix():
    assert folder_of("/imports/dentalia-web/") is None
    assert folder_of("/imports/dentalia-sftp/") is None
    assert folder_of("/imports/dentalia-web//x.pdf") is None


def test_a_file_seen_in_two_folders_names_both(conn):
    doc_id = _doc(conn, "h-two-folders")
    _fetch(conn, "/imports/dentalia-sftp/KERR/a.pdf", "h-two-folders")
    _fetch(conn, "/imports/dentalia-web/DENSTPLY/b.pdf", "h-two-folders")
    _fetch(conn, "/imports/dentalia-web/KERR/c.pdf", "h-two-folders")
    assert folders_for_docs(conn, [doc_id]) == {doc_id: ["DENSTPLY", "KERR"]}


def test_docs_without_a_folder_are_absent(conn):
    a = _doc(conn, "h-upload")
    b = _doc(conn, "h-none")
    _fetch(conn, "upload:abc", "h-upload")
    assert folders_for_docs(conn, [a, b]) == {}


def test_empty_list_returns_empty_dict(conn):
    assert folders_for_docs(conn, []) == {}


def test_normalize_folder_drops_punctuation_and_case():
    assert normalize_folder("Scheu-Dental") == normalize_folder("SCHEU DENTAL") == "SCHEUDENTAL"


def _mfr(conn, canonical, code=None):
    mid = conn.execute(
        "INSERT INTO manufacturer (canonical_name) VALUES (%s) RETURNING id",
        (canonical,),
    ).fetchone()["id"]
    if code:
        conn.execute(
            "INSERT INTO vendor_master (code_source, code, name, import_batch) "
            "VALUES ('LJ',%s,%s,'t')",
            (code, canonical),
        )
        conn.execute(
            "INSERT INTO manufacturer_bc_code (code_source, code, manufacturer_id, source) "
            "VALUES ('LJ',%s,%s,'playbook')",
            (code, mid),
        )
    return mid


def test_a_mapped_folder_resolves_its_codes_to_manufacturers(conn):
    _mfr(conn, "KERRHAWE", "021")
    _mfr(conn, "SYBRONENDO", "326")
    _mfr(conn, "ORMCO", "299")
    _mfr(conn, "UNRELATED", "999")
    assert manufacturers_for_folder(conn, "KERR") == (
        ["KERRHAWE", "ORMCO", "SYBRONENDO"],
        "mapped",
    )


def test_a_folder_named_like_a_manufacturer_means_it(conn):
    _mfr(conn, "SCHEU-DENTAL")
    _mfr(conn, "OTHER")
    assert manufacturers_for_folder(conn, "Scheu Dental") == (["SCHEU-DENTAL"], "name")


def test_an_unknown_folder_means_nothing(conn):
    _mfr(conn, "SCHEU-DENTAL")
    assert manufacturers_for_folder(conn, "PANTHER-SUN") == ([], "none")


def test_a_code_with_no_manufacturer_row_is_skipped_not_an_error(conn):
    assert manufacturers_for_folder(conn, "GC") == ([], "none")


def test_a_mapped_folder_never_falls_back_to_name_matching(conn):
    _mfr(conn, "GC")  # name matches the folder, but no row for code 008
    assert manufacturers_for_folder(conn, "GC") == ([], "none")
