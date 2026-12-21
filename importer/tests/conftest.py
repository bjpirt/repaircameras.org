"""Shared fixtures.

Every test runs against temporary paths: `isolate_paths` (autouse) points
process_library at a tmp library.json / raw-files / processed-files / backups
before each test, and `real_library_untouched` fails the session if the real
library.json changed while the tests ran.
"""

import hashlib
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import process_library as pl  # noqa: E402

REAL_LIBRARY = os.path.join(ROOT, "library.json")


def _fingerprint(path):
    if not os.path.exists(path):
        return None
    with open(path, "rb") as f:
        return os.path.getmtime(path), hashlib.sha256(f.read()).hexdigest()


@pytest.fixture(scope="session", autouse=True)
def real_library_untouched():
    before = _fingerprint(REAL_LIBRARY)
    yield
    assert _fingerprint(REAL_LIBRARY) == before, "tests modified the real library.json"


@pytest.fixture(autouse=True)
def isolate_paths(tmp_path, monkeypatch):
    """Point every path process_library writes to at tmp_path."""
    paths = {
        "LIBRARY_PATH": tmp_path / "library.json",
        "BACKUP_DIR": tmp_path / "library-backups",
        "INCOMING": tmp_path / "raw-files",
        "PROCESSED": tmp_path / "processed-files",
    }
    for name, path in paths.items():
        monkeypatch.setattr(pl, name, str(path))
    (tmp_path / "raw-files").mkdir()
    monkeypatch.setattr(pl, "_STORE", None)
    import duplicates
    monkeypatch.setattr(duplicates, "PAGE_RESULTS_PATH", str(tmp_path / "page-duplicates.json"))
    from pipeline import config
    monkeypatch.setattr(config, "CONFIG_PATH", str(tmp_path / "config.json"))
    from library_app import thumbs
    monkeypatch.setattr(thumbs, "THUMB_DIR", str(tmp_path / "thumbnail-cache"))
    assert pl.LIBRARY_PATH != REAL_LIBRARY
    return paths


# --------------------------------------------------------------------------- #
# Sample library
# --------------------------------------------------------------------------- #

def about(make, model, ptype="film-cameras"):
    """A Products proposal: what a row about this product lists."""
    return f"({make}, {model}, {ptype})"


def make_row(file_id, raw_path, state="new", **fields):
    """A row with every column. Manufacturer=, Model= and ProductType= (the
    columns the library used to have) are shorthand for a Products that leads
    with that product, as a proposal, unless Products is given."""
    make, model = fields.pop("Manufacturer", ""), fields.pop("Model", "")
    ptype = fields.pop("ProductType", "") or "film-cameras"
    if make and model and "Products" not in fields:
        fields["Products"] = about(make, model, ptype)
    row = {c: "" for c in pl.COLUMNS}
    row.update(FileID=file_id, RawPath=raw_path, State=state, **fields)
    return row


def sample_rows():
    """A small library covering every state the tools care about."""
    rows = [
        make_row("aaa000000001", "s3/Nikon-F3-Repair.pdf", "new",
                 ProductType="film-cameras", DocType="repair-manual", Manufacturer="Nikon",
                 Model="F3", Pages="3"),
        make_row("aaa000000002", "s3/Pentax-6x7-2.pdf", "new",
                 ProductType="film-cameras", Manufacturer="Pentax", Model="6x7", Pages="3",
                 Notes="dup: s3/copy.pdf"),
        make_row("aaa000000003", "found/canon_camera_ae1.pdf", "guessed",
                 ProductType="film-cameras", DocType="service-manual", Manufacturer="Canon",
                 Model="AE-1", Pages="3"),
        make_row("aaa000000004", "found/minolta_x700.pdf", "guessed",
                 ProductType="film-cameras", DocType="guide", Manufacturer="Minolta",
                 Model="X-700", Pages="3",
                 Notes="claude: suggests out-of-scope: owner's manual"),
        make_row("aaa000000005", "found/olympus_om1.pdf", "guessed",
                 ProductType="film-cameras", DocType="repair-manual", Manufacturer="Olympus",
                 Model="OM-1", Pages="3"),
        make_row("aaa000000006", "s3/Leica-M3-Service.pdf", "ready",
                 ProductType="film-cameras", DocType="service-manual", Source="official",
                 Manufacturer="Leica", Model="M3", Title="Leica M3 Service Manual",
                 Description="Hand-written description", Pages="3"),
        make_row("aaa000000007", "s3/Kodak-Retina-IIIc.pdf", "processed",
                 ProductType="film-cameras", DocType="parts-list", Manufacturer="Kodak",
                 Model="Retina IIIc", ArchiveId="repaircameras-kodak-retina-iiic-parts-list",
                 ArchiveThumbnail="2026-11-01", RepoUpdated="2026-11-02", Pages="3",
                 Title="Kodak Retina IIIc Parts List",
                 Description="Parts List for the Kodak Retina IIIc"),
        make_row("aaa000000008", "s3/broken.pdf", "error", Notes="encrypted"),
        make_row("aaa000000009", "s3/Camera-Craftsman-May-June-1960.pdf", "new",
                 DocType="issue", Series="camera-craftsman", IssueDate="1960-0506", Pages="3"),
    ]
    for row in rows:
        if row["State"] in ("new", "guessed"):
            pl.derive_row(row)
    return rows


@pytest.fixture
def library(isolate_paths):
    """A tmp library.json holding sample_rows(); returns its path."""
    path = isolate_paths["LIBRARY_PATH"]
    store = pl.LibraryStore(str(path), pl.COLUMNS)
    store.load()
    store.save(sample_rows())
    pl._STORE = None
    return str(path)


def read_library(path=None):
    with open(path or pl.LIBRARY_PATH, encoding="utf-8") as f:
        return {r["FileID"]: r for r in json.load(f)}


@pytest.fixture
def raw_pdfs(isolate_paths, library):
    """Real (tiny) PDFs under the tmp raw-files/ for every row of the library,
    each page carrying text so pdftotext has something to return. The FileIDs in
    the library are rewritten to the real hashes so scan recognises them."""
    import pikepdf

    incoming = isolate_paths["INCOMING"]
    rows = list(read_library().values())
    for row in rows:
        path = incoming / row["RawPath"]
        path.parent.mkdir(parents=True, exist_ok=True)
        write_text_pdf(str(path), [f"{row['RawPath']} page {i}" for i in (1, 2, 3)])
        row["FileID"] = pl.sha256_short(str(path))
    os.unlink(pl.LIBRARY_PATH)
    store = pl.LibraryStore(pl.LIBRARY_PATH, pl.COLUMNS)
    store.load()
    store.save(rows)
    pl._STORE = None
    return {r["RawPath"]: r["FileID"] for r in rows}


def write_text_pdf(path, page_texts):
    """A minimal PDF with one line of Helvetica text per page."""
    import pikepdf

    pdf = pikepdf.new()
    font = pdf.make_indirect(pikepdf.Dictionary(
        Type=pikepdf.Name.Font, Subtype=pikepdf.Name.Type1, BaseFont=pikepdf.Name.Helvetica))
    for text in page_texts:
        safe = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        content = pdf.make_stream(f"BT /F1 12 Tf 72 720 Td ({safe}) Tj ET".encode())
        page = pikepdf.Dictionary(
            Type=pikepdf.Name.Page, MediaBox=[0, 0, 612, 792], Contents=content,
            Resources=pikepdf.Dictionary(Font=pikepdf.Dictionary(F1=font)))
        pdf.pages.append(pikepdf.Page(page))
    pdf.save(path)


# --------------------------------------------------------------------------- #
# The browser app
# --------------------------------------------------------------------------- #

@pytest.fixture
def app_library(isolate_paths, library):
    """The sample library with a real PDF behind every row (FileIDs unchanged —
    the app doesn't check hashes)."""
    for row in read_library().values():
        path = isolate_paths["INCOMING"] / row["RawPath"]
        path.parent.mkdir(parents=True, exist_ok=True)
        write_text_pdf(str(path), [row["RawPath"]])
    return library


def fake_process_command(script=None):
    """A stand-in for `process --status-lines`: a status line, a log line, done.
    `script` replaces the body (Python source) for tests that need more."""
    import sys
    body = script or (
        "import time\n"
        "print('@@status {\"stage\": \"upload\", \"text\": \"Uploading 1 of 1: a.pdf\"}', flush=True)\n"
        "print('upload: 1 uploaded', flush=True)\n"
        "time.sleep(0.3)\n"
        "print('@@status {\"stage\": \"done\", \"text\": \"Finished\"}', flush=True)\n")
    return [sys.executable, "-c", body]


def fake_commands(script=None):
    """The job runner's commands, every kind replaced by fake_process_command."""
    from library_app import jobs
    return dict.fromkeys(jobs.KINDS, fake_process_command(script))


@pytest.fixture
def app_server(app_library):
    """The app on a free localhost port; yields its base URL."""
    import threading
    from library_app.server import make_server

    server = make_server(0)
    # Never the real `process`: it would run against the real library and IA.
    server.job.commands = fake_commands()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address[:2]
    try:
        yield f"http://{host}:{port}", server
    finally:
        server.shutdown()
        server.server_close()


# --------------------------------------------------------------------------- #
# Suspected duplicates
# --------------------------------------------------------------------------- #

def make_duplicate_pairs():
    """Turn two guessed sample rows into suspected duplicates of existing ones:
      aaa000000003 (canon_camera_ae1.pdf) -> aaa000000007, a processed Kodak Retina IIIc
      aaa000000005 (olympus_om1.pdf)      -> aaa000000006, a ready Leica M3
    All three-page documents, so the page counts match."""
    import duplicates

    store = pl.LibraryStore(pl.LIBRARY_PATH, pl.COLUMNS)
    rows = store.load()
    by_id = {r["FileID"]: r for r in rows}
    by_id["aaa000000003"].update(Products=about("Kodak", "Retina IIIc"))
    by_id["aaa000000005"].update(Products=about("Leica", "M3"))
    duplicates.refresh(rows)
    store.save(rows)
    pl._STORE = None


@pytest.fixture
def dup_library(app_library):
    make_duplicate_pairs()
    return app_library


@pytest.fixture
def dup_server(dup_library, app_server):
    return app_server


def write_page_results(*relationships):
    """A find_duplicates.py --json file. Each relationship is
    (verdict, raw_path_a, raw_path_b, pages_a, pages_b, matched, [(a_from, a_to, b_from, b_to)])."""
    import duplicates

    out = []
    for verdict, a, b, pages_a, pages_b, matched, runs in relationships:
        out.append({"verdict": verdict,
                    "a": os.path.join(pl.INCOMING, a), "b": os.path.join(pl.INCOMING, b),
                    "pages_a": pages_a, "pages_b": pages_b, "matched_pages": matched,
                    "ratio": 1.0,
                    "runs": [{"a_from": af, "a_to": at, "b_from": bf, "b_to": bt,
                              "matched": at - af + 1} for af, at, bf, bt in runs]})
    with open(duplicates.PAGE_RESULTS_PATH, "w") as f:
        json.dump({"relationships": out}, f)
