"""Supplier folder(s) a document was imported from.

Backfill files live under `/imports/<source>/<FOLDER>/...`; the first segment
after the prefix is the supplier folder. A document's folders are read from the
fetch_log rows sharing its content_hash (the same file can sit in several).
"""

from __future__ import annotations

IMPORT_PREFIXES: tuple[str, ...] = (
    "/imports/dentalia-web/",
    "/imports/dentalia-sftp/",
)


def folder_of(url: str) -> str | None:
    """First path segment after an import prefix, or None."""
    for prefix in IMPORT_PREFIXES:
        if url.startswith(prefix):
            segment = url[len(prefix):].split("/", 1)[0]
            return segment or None
    return None


def normalize_folder(name: str) -> str:
    """Upper-case and drop every non-alphanumeric character."""
    return "".join(c for c in name if c.isalnum()).upper()


def folders_for_docs(conn, doc_ids: list[int]) -> dict[int, list[str]]:
    """doc_id -> sorted unique folders; docs with none are absent."""
    if not doc_ids:
        return {}
    rows = conn.execute(
        "SELECT d.doc_id, f.url_normalized "
        "FROM document d JOIN fetch_log f ON f.content_hash = d.content_hash "
        "WHERE d.doc_id = ANY(%s)",
        (list(doc_ids),),
    ).fetchall()
    found: dict[int, set[str]] = {}
    for r in rows:
        folder = folder_of(r["url_normalized"])
        if folder:
            found.setdefault(r["doc_id"], set()).add(folder)
    return {d: sorted(fs) for d, fs in found.items()}


# Folder name -> BC vendor codes (docs/decisions.md, 2026-12-09). A folder listed here resolves only
# through its codes; any other folder falls back to matching manufacturer names.
FOLDER_BC_CODES: dict[str, tuple[str, ...]] = {
    "DENSTPLY": ("035", "022", "012"),
    "KERR": ("021", "326", "299"),
    "3M-ZDAJ SOLVENTUM": ("006", "334"),
    "GC": ("008",),
    "DURR DENTAL": ("023",),
    "ACTEON": ("10094",),
    "STRAUMANN": ("002",),
    "EMDOGAIN": ("002",),
    "3SHAPE": ("10005", "10004", "10003"),
    "AMBER MILL": ("10122",),
    "MIYO": ("10127",),
    "AMANN GIRRBACH": ("159",),
    "ASA": ("042",),
    "ASIGA": ("10008",),
    "DIRECTA": ("363",),
    "DR. MAYER ROKAVICE": ("10173",),
    "HAHNENKRAT": ("037",),
    "RENFERT-SAMO EASYCURE": ("016",),
    "RHEIN": ("128",),
    "TUPEL 3D": ("10197",),
    "ZLATARNA CELJE": ("340",),
}


def manufacturers_for_folder(conn, folder: str) -> tuple[list[str], str]:
    """Canonical manufacturer names for an import folder, with the basis.

    Basis is "mapped" (folder is in FOLDER_BC_CODES, resolved via its BC codes),
    "name" (folder not in the constant, matched on normalized canonical name) or
    "none". A mapped folder never falls back to name matching.
    """
    codes = FOLDER_BC_CODES.get(folder)
    if codes is not None:
        rows = conn.execute(
            "SELECT DISTINCT m.canonical_name FROM manufacturer_bc_code b "
            "JOIN manufacturer m ON m.id = b.manufacturer_id "
            "WHERE b.code = ANY(%s) ORDER BY m.canonical_name",
            (list(codes),),
        ).fetchall()
        names = [r["canonical_name"] for r in rows]
        return (names, "mapped") if names else ([], "none")
    target = normalize_folder(folder)
    if not target:
        return [], "none"
    rows = conn.execute("SELECT canonical_name FROM manufacturer").fetchall()
    names = sorted(
        {r["canonical_name"] for r in rows if normalize_folder(r["canonical_name"]) == target}
    )
    return (names, "name") if names else ([], "none")
