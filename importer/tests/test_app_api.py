"""The app over HTTP: every endpoint, against a tmp library."""

import json
import sys
import urllib.error
import urllib.request

import pytest

import process_library as pl
from conftest import read_library
from library_store import LibraryStore


def request(base, path, body=None, raw=None):
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    req = urllib.request.Request(base + path, data=data,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, r.headers.get("Content-Type", ""), r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Content-Type", ""), e.read()


def get_json(base, path):
    status, _, body = request(base, path)
    return status, json.loads(body)


def post_json(base, path, body=None, raw=None):
    status, _, out = request(base, path, body, raw)
    return status, json.loads(out)


@pytest.fixture
def base(app_server):
    return app_server[0]


# -- pages and static files ---------------------------------------------------

@pytest.mark.parametrize("path", ["/", "/edit/aaa000000003"])
def test_pages(base, path):
    status, ctype, body = request(base, path)
    assert status == 200 and ctype.startswith("text/html") and b"<html" in body


def test_edit_page_unknown_record(base):
    assert request(base, "/edit/nope")[0] == 404


def test_static_files(base):
    for name, ctype in [("app.css", "text/css"), ("common.js", "text/javascript")]:
        status, got, _ = request(base, f"/static/{name}")
        assert status == 200 and got.startswith(ctype)
    assert request(base, "/static/missing.js")[0] == 404
    assert request(base, "/static/..%2Frecords.py")[0] == 404
    assert request(base, "/static/records.py")[0] == 404


def test_unknown_route(base):
    assert request(base, "/api/nope")[0] == 404


# -- reading ------------------------------------------------------------------

def test_rows(base):
    status, rows = get_json(base, "/api/rows")
    assert status == 200 and len(rows) == len(read_library())
    assert set(rows[0]) == {"FileID", "RawPath", "State", "ProductType", "DocType", "Source",
                            "Manufacturer", "Model", "Title", "ArchiveId", "Pages",
                            "DuplicateOf", "DuplicateLevels", "Notes"}


def test_row(base):
    status, view = get_json(base, "/api/row/aaa000000004")
    assert status == 200
    assert view["product"]["Model"] == "X-700"
    assert view["claude_note"] == "suggests out-of-scope: owner's manual"
    assert (view["read_only"], view["derives"]) == (False, True)
    assert get_json(base, "/api/row/aaa000000007")[1]["read_only"] is True
    assert get_json(base, "/api/row/nope")[0] == 404


def test_row_carries_its_table_row(base):
    """The edit page checks a saved record against the table's filter with it."""
    table = {r["FileID"]: r for r in get_json(base, "/api/rows")[1]}
    for file_id in ("aaa000000004", "aaa000000007"):
        assert get_json(base, f"/api/row/{file_id}")[1]["table_row"] == table[file_id]
    saved = post_json(base, "/api/row/aaa000000004", {"fields": {}, "action": "later"})[1]
    assert saved["table_row"]["State"] == "later"


def test_meta(base):
    status, meta = get_json(base, "/api/meta")
    assert status == 200 and meta["states"] == pl.STATES and "Nikon" in meta["makes"]


def test_pdf(base):
    status, ctype, body = request(base, "/pdf/aaa000000001")
    assert status == 200 and ctype == "application/pdf" and body.startswith(b"%PDF")
    assert request(base, "/pdf/nope")[0] == 404


def test_pdf_outside_raw_files_refused(base):
    s = LibraryStore(pl.LIBRARY_PATH, pl.COLUMNS)
    rows = s.load()
    rows[0]["RawPath"] = "../library.json"
    s.save(rows)
    assert request(base, f"/pdf/{rows[0]['FileID']}")[0] == 404


# -- preview ------------------------------------------------------------------

def test_preview_does_not_write(base):
    before = open(pl.LIBRARY_PATH, "rb").read()
    status, result = post_json(base, "/api/preview/aaa000000003", {"fields": {"Products": "(Canon, AE-1P, film-cameras)"}})
    assert status == 200
    assert result["derived"]["Title"] == "Canon AE-1P Service Manual"
    assert open(pl.LIBRARY_PATH, "rb").read() == before


def test_preview_flags_output_path_clash(base):
    rows = read_library()
    fields = {c: rows["aaa000000005"][c] for c in
              ("DocType", "Products")}
    status, result = post_json(base, "/api/preview/aaa000000003", {"fields": fields})
    assert any("aaa000000005" in w for w in result["warnings"])


# -- saving -------------------------------------------------------------------

def test_save_keeps_state(base):
    status, result = post_json(base, "/api/row/aaa000000003",
                               {"fields": {"Products": "(Canon, AE-1 Program, film-cameras)"}, "action": "save"})
    assert status == 200
    row = read_library()["aaa000000003"]
    assert (row["State"], row["Products"]) == ("guessed", "(Canon, AE-1 Program, film-cameras)")
    assert row["Title"] == "Canon AE-1 Program Service Manual"
    assert result["row"]["Title"] == row["Title"]


@pytest.mark.parametrize("action,state", [("confirm", "ready"), ("later", "later"), ("error", "error"),
                                          ("out-of-scope", "out-of-scope"),
                                          ("duplicate", "duplicate"), ("multifile", "multifile")])
def test_actions(base, action, state):
    status, _ = post_json(base, "/api/row/aaa000000005", {"fields": {}, "action": action})
    assert status == 200 and read_library()["aaa000000005"]["State"] == state


def test_non_editable_fields_ignored(base):
    post_json(base, "/api/row/aaa000000003",
              {"fields": {"FileID": "x", "ArchiveId": "hacked", "Title": "Mine"}})
    row = read_library()["aaa000000003"]
    assert row["ArchiveId"] == "" and row["Title"] != "Mine"
    assert "x" not in read_library()


def test_processed_save_refused(base):
    before = read_library()["aaa000000007"]
    status, result = post_json(base, "/api/row/aaa000000007", {"fields": {"Products": "kodak/x"}})
    assert status == 409 and "read-only" in result["error"]
    assert read_library()["aaa000000007"] == before


def test_bad_requests(base):
    assert post_json(base, "/api/row/aaa000000003", raw=b"{not json")[0] == 400
    assert post_json(base, "/api/row/aaa000000003", raw=b"[1, 2]")[0] == 400
    assert post_json(base, "/api/row/aaa000000003", {"action": "explode"})[0] == 400
    assert post_json(base, "/api/row/nope", {"fields": {}})[0] == 404


def test_save_merges_with_other_writer(base):
    """Someone else (an agent, scan) edits a different row between our loads."""
    other = LibraryStore(pl.LIBRARY_PATH, pl.COLUMNS)
    rows = other.load()
    status, _ = post_json(base, "/api/row/aaa000000003", {"fields": {"Products": "(Canon, AE-1P, film-cameras)"}})
    next(r for r in rows if r["FileID"] == "aaa000000001")["Notes"] = "F3/T"
    other.save(rows)
    lib = read_library()
    assert lib["aaa000000003"]["Products"] == "(Canon, AE-1P, film-cameras)"
    assert lib["aaa000000001"]["Notes"] == "F3/T"


def test_binds_to_localhost_only(app_server):
    assert app_server[1].server_address[0] == "127.0.0.1"


# -- the Process Files run ----------------------------------------------------

def wait_finished(base, timeout=10):
    import time
    end = time.time() + timeout
    while time.time() < end:
        status, job = get_json(base, "/api/process")
        if not job["running"]:
            return job
        time.sleep(0.05)
    raise AssertionError("run never finished")


def test_process_not_started_yet(base):
    status, job = get_json(base, "/api/process")
    assert status == 200 and job["running"] is False and job["started"] is None


def test_process_runs_and_reports(base):
    status, job = post_json(base, "/api/process", {})
    assert status == 200 and job["running"]
    job = wait_finished(base)
    assert job["returncode"] == 0 and job["log"] == ["upload: 1 uploaded"]
    assert job["status"]["text"] == "Finished"
    assert get_json(base, "/api/process?since=1")[1]["log"] == []


def test_process_refuses_a_second_run_and_can_stop(app_server):
    base, server = app_server
    from conftest import fake_commands
    server.job.commands = fake_commands("import time; time.sleep(30)")
    assert post_json(base, "/api/process", {})[0] == 200
    status, out = post_json(base, "/api/process", {})
    assert status == 409 and "already" in out["error"]
    status, job = post_json(base, "/api/process/stop", {})
    assert status == 200
    assert wait_finished(base)["returncode"] != 0


def test_scan_and_process_run_their_own_commands(app_server):
    base, server = app_server
    server.job.commands = {
        "scan": [sys.executable, "-c", "print('scanned')"],
        "process": [sys.executable, "-c", "print('processed')"],
    }
    status, job = post_json(base, "/api/process", {"kind": "scan"})
    assert status == 200 and job["kind"] == "scan"
    assert wait_finished(base)["log"] == ["scanned"]
    status, job = post_json(base, "/api/process", {})       # process is the default
    assert status == 200 and job["kind"] == "process"
    assert wait_finished(base)["log"] == ["processed"]


def test_a_scan_blocks_a_process_run(app_server):
    base, server = app_server
    from conftest import fake_commands
    server.job.commands = fake_commands("import time; time.sleep(30)")
    assert post_json(base, "/api/process", {"kind": "scan"})[0] == 200
    status, out = post_json(base, "/api/process", {"kind": "process"})
    assert status == 409 and "scan run is already" in out["error"]
    post_json(base, "/api/process/stop", {})
    wait_finished(base)


def test_unknown_run_kind_refused(base):
    status, out = post_json(base, "/api/process", {"kind": "deploy"})
    assert status == 400 and "deploy" in out["error"]
    assert get_json(base, "/api/process")[1]["started"] is None


def test_process_since_must_be_a_number(base):
    assert get_json(base, "/api/process?since=x")[0] == 400
