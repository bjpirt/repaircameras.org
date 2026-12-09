"""pipeline/: `process` moving rows ready → uploaded → archived → processed, with
corrections, adopt, rederive, config and status lines. The Internet Archive is a
fake (FakeIA), and tagging just copies the file — pikepdf isn't under test."""

import json
import os
import shutil

import pytest

import process_library as pl
from conftest import make_row, read_library
from pipeline import archive, config, progress

STEM = "nikon-f3-repair-manual"
ID = f"repaircameras-{STEM}"


# -- a fake Internet Archive ------------------------------------------------------

class Response:
    def __init__(self, status_code=200, content=b"\xff\xd8 jpeg"):
        self.status_code, self.content, self.text = status_code, content, ""

    def raise_for_status(self):
        pass


class FakeIA:
    def __init__(self):
        self.items = {}           # identifier -> {"files", "metadata", "tasks"}
        self.uploads, self.patches, self.derives = [], [], []

    def add(self, identifier, name, size, thumb=False, metadata=None):
        files = [{"name": name, "source": "original", "size": str(size)}]
        self.items[identifier] = {"files": files, "metadata": dict(metadata or {}), "tasks": {}}
        if thumb:
            self.thumbnail(identifier)

    def thumbnail(self, identifier):
        self.items[identifier]["files"].append({"name": pl.IA_THUMB, "source": "derivative"})

    def upload(self, path, identifier, metadata):
        self.uploads.append(identifier)
        self.add(identifier, os.path.basename(path), os.path.getsize(path), metadata=metadata)
        return f"https://archive.org/details/{identifier}"

    def get_item(self, identifier):
        return FakeItem(self, identifier)


class FakeItem:
    def __init__(self, ia, identifier):
        self.ia, self.identifier = ia, identifier
        data = ia.items.get(identifier)
        self.exists = data is not None
        self.files = data["files"] if data else []
        self.metadata = data["metadata"] if data else {}

    def modify_metadata(self, patch):
        self.ia.patches.append((self.identifier, patch))
        self.metadata.update(patch)
        return Response()

    def get_task_summary(self):
        return self.ia.items[self.identifier]["tasks"]

    def derive(self, remove_derived=None):
        self.ia.derives.append((self.identifier, remove_derived))
        return Response()


class FakeSession:
    def get(self, url, timeout=None):
        return Response()


@pytest.fixture
def ia(monkeypatch):
    import internetarchive
    fake = FakeIA()
    monkeypatch.setattr(internetarchive, "get_item", fake.get_item)
    monkeypatch.setattr(internetarchive, "get_session", lambda: FakeSession())
    monkeypatch.setattr(pl, "ia_credentials_ok", lambda: (True, ""))
    monkeypatch.setattr(pl, "wait_for_ia_capacity", lambda identifier="": True)
    monkeypatch.setattr(pl, "upload_to_archive", fake.upload)
    monkeypatch.setattr(pl, "tag_pdf", lambda src, dst, row: src != dst and shutil.copyfile(src, dst))
    return fake


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "repo"
    (root / "site" / "_data" / "ia").mkdir(parents=True)
    (root / "site" / "cameras").mkdir()
    (root / "site" / "lenses").mkdir()
    return root


@pytest.fixture
def configured(repo):
    """config.json naming the checkout, so `process` needs no --repo."""
    with open(config.CONFIG_PATH, "w") as fh:
        json.dump({"repo_path": str(repo)}, fh)
    return repo


def nikon(state="ready", **kw):
    fields = dict(ProductType="film-cameras", DocType="repair-manual", Source="official",
                  Manufacturer="Nikon", Model="F3")
    fields.update(kw)
    row = make_row("n1", "n.pdf", state, **fields)
    pl.derive_row(row)
    row.update(kw)                      # anything given wins over derivation
    return row


def save(*rows):
    store = pl.LibraryStore(pl.LIBRARY_PATH, pl.COLUMNS)
    store.load()
    store.save(list(rows))
    pl._STORE = None


def stage_file(row, content=b"%PDF-1.4 compressed"):
    path = pl.resolve_output_path(row)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(content)
    return path


def process(*extra):
    pl._STORE = None
    try:
        pl.main(["process", "--no-scan", *extra])
    except SystemExit as e:
        code = e.code
    else:
        code = 0
    pl._STORE = None
    return code


def row_n1():
    return read_library()["n1"]


# -- the whole journey ------------------------------------------------------------

def test_a_row_goes_all_the_way_across_runs(ia, configured, capsys):
    row = nikon()
    save(row)
    stage_file(row)

    assert process() == 0
    r = row_n1()
    assert (r["State"], r["ArchiveId"]) == ("uploaded", ID)
    assert r["ArchiveUploaded"] and not r["ArchiveThumbnail"]
    assert ia.uploads == [ID]

    assert process() == 0                     # IA still deriving: it waits
    assert row_n1()["State"] == "uploaded"
    assert "still waiting on IA" in capsys.readouterr().out

    ia.thumbnail(ID)
    assert process() == 0                     # thumbnail → archived → linked, one run
    r = row_n1()
    assert (r["State"], bool(r["ArchiveThumbnail"]), bool(r["RepoUpdated"])) == \
        ("processed", True, True)
    descriptor = json.loads((configured / "site/_data/ia" / f"{STEM}.json").read_text())
    assert descriptor["title"] == "Nikon F3 Repair Manual"
    assert ia.uploads == [ID]                 # never uploaded twice


def test_backs_up_before_writing(ia, configured):
    save(nikon("guessed"))
    process()
    assert any(n.endswith("-process.json") for n in os.listdir(pl.BACKUP_DIR))


def test_dry_run_changes_nothing(ia, configured):
    row = nikon()
    save(row)
    stage_file(row)
    before = read_library()
    assert process("--dry-run") == 0
    assert read_library() == before and ia.uploads == []
    assert not os.path.exists(pl.BACKUP_DIR)


def test_limit_counts_uploads_only(ia, configured):
    rows = [nikon(), make_row("u2", "u.pdf", "uploaded", ArchiveId="repaircameras-x",
                              OutputPath="cameras/nikon/x.pdf")]
    rows.append(nikon(Model="FM2"))
    rows[-1]["FileID"] = "n2"
    ia.add("repaircameras-x", "x.pdf", 10, thumb=True)
    save(*rows)
    for r in rows:
        if r["State"] == "ready":
            stage_file(r)
    process("--limit", "1")
    lib = read_library()
    assert len(ia.uploads) == 1
    assert lib["u2"]["State"] in ("archived", "processed")   # checked despite the limit


def test_incomplete_rows_are_held_back(ia, configured, capsys):
    save(nikon(Manufacturer="", Title="", Description=""))
    process()
    assert row_n1()["State"] == "ready" and ia.uploads == []
    assert "incomplete metadata" in capsys.readouterr().out


def test_skip_upload_tags_but_sends_nothing(ia, configured):
    row = nikon()
    save(row)
    stage_file(row)
    process("--skip-upload")
    assert row_n1()["State"] == "ready" and ia.uploads == []


def test_published_row_with_no_copy_left_is_compressed_from_raw(ia, configured, monkeypatch):
    """A row first published from the site's retired site/files/ has no staged copy;
    --force-upload recompresses the raw scan rather than skipping."""
    row = nikon("processed", PublishedPath="nikon/nikon-f3-repair-manual.pdf",
                ArchiveId=ID, ArchiveUploaded="2026-08-01", ArchiveThumbnail="2026-08-01",
                RepoUpdated="2026-08-02")
    save(row)
    with open(os.path.join(pl.INCOMING, "n.pdf"), "wb") as fh:
        fh.write(b"%PDF-1.4 raw scan")
    ia.add(ID, f"{STEM}.pdf", 10, thumb=True)
    compressed = []
    monkeypatch.setattr(pl, "find_pdfcompress", lambda: ("pdfcompress", ""))

    def fake_compress(exe, src, dst, opts, verbose=False):
        compressed.append(src)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(src, dst)
        return os.path.getsize(dst)
    monkeypatch.setattr(pl, "compress_to", fake_compress)

    assert process("--force-upload") == 0
    assert compressed == [os.path.join(pl.INCOMING, "n.pdf")]
    assert ia.uploads == [ID]
    assert row_n1()["State"] == "processed"


def test_a_row_that_would_reuse_another_rows_item_is_held_back(ia, configured, capsys):
    published = nikon("processed", ArchiveId=ID, ArchiveThumbnail="2026-08-01",
                      RepoUpdated="2026-08-02")
    newcomer = nikon()                     # same make/model/type: same file, same item
    newcomer["FileID"] = "n2"
    save(published, newcomer)
    stage_file(published)
    assert process() == 0
    lib = read_library()
    assert ia.uploads == [] and lib["n2"]["State"] == "ready" and not lib["n2"]["ArchiveId"]
    out = capsys.readouterr().out
    assert "holding back" in out and "n1 (processed)" in out


def test_adopt_never_claims_another_rows_item(ia, configured, capsys):
    published = nikon("processed", ArchiveId=ID, ArchiveThumbnail="2026-08-01",
                      RepoUpdated="2026-08-02")
    newcomer = nikon()
    newcomer["FileID"] = "n2"
    ia.add(ID, f"{STEM}.pdf", 10, thumb=True)
    save(published, newcomer)
    process("--adopt")
    assert not read_library()["n2"]["ArchiveId"] and ia.uploads == []
    assert "skip " + ID in capsys.readouterr().out


# -- check ------------------------------------------------------------------------

def uploaded_row(**kw):
    return nikon("uploaded", **{"ArchiveId": ID, "ArchiveUploaded": "2026-11-20", **kw})


def test_indexed_without_thumbnail_waits(ia, configured, capsys):
    row = uploaded_row()
    save(row)
    ia.add(ID, f"{STEM}.pdf", 10)
    process()
    r = row_n1()
    assert r["State"] == "uploaded" and r["ArchiveVerified"] and not r["ArchiveThumbnail"]
    assert "uploaded 2026-11-20" in capsys.readouterr().out
    assert ia.derives == []                   # report only, unless asked


def test_rederive_only_when_asked_and_nothing_queued(ia, configured):
    save(uploaded_row())
    ia.add(ID, f"{STEM}.pdf", 10)
    ia.items[ID]["tasks"] = {"queued": 1}
    process("--rederive")
    assert ia.derives == []                   # a task is already queued
    ia.items[ID]["tasks"] = {}
    process("--rederive")
    assert ia.derives == [(ID, "*")]          # completed without a thumbnail: rebuild
    ia.items[ID]["tasks"] = {"error": 1}
    process("--rederive")
    assert ia.derives[-1] == (ID, None)       # errored: plain re-run


def test_missing_item_is_noted_after_a_while(ia, configured):
    save(uploaded_row(ArchiveUploaded="2026-01-01"))
    process()
    r = row_n1()
    assert r["State"] == "uploaded" and "ia: not on IA" in r["Notes"]
    ia.add(ID, f"{STEM}.pdf", 10, thumb=True)
    process()
    assert "ia:" not in row_n1()["Notes"]


# -- corrections --------------------------------------------------------------------

def test_corrected_row_sends_only_changed_fields_and_returns(ia, configured):
    row = nikon("archived", ArchiveId=ID, ArchiveThumbnail="2026-11-20")
    ia.add(ID, f"{STEM}.pdf", 10, thumb=True, metadata=pl.build_ia_metadata(row))
    row.update(State="corrected", TitleOverride="Nikon F3 Repair Manual (Russian)")
    pl.derive_row(row)
    save(row)
    process()
    (identifier, patch), = ia.patches
    assert identifier == ID and patch == {"title": "Nikon F3 Repair Manual (Russian)"}
    # Back to archived — and then on through the link stage, since it was waiting.
    assert row_n1()["State"] == "processed" and ia.uploads == []


def test_correcting_a_processed_row_rewrites_its_descriptor(ia, configured):
    row = nikon("processed", ArchiveId=ID, ArchiveThumbnail="2026-11-20",
                RepoUpdated="2026-11-21")
    ia.add(ID, f"{STEM}.pdf", 10, thumb=True, metadata=pl.build_ia_metadata(row))
    descriptor = configured / "site/_data/ia" / f"{STEM}.json"
    descriptor.parent.mkdir(parents=True, exist_ok=True)
    descriptor.write_text(json.dumps({"identifier": ID, "file": f"{STEM}.pdf",
                                      "title": row["Title"], "description": row["Description"],
                                      "size": 10}))
    row.update(State="corrected", DescriptionOverride="Russian edition")
    pl.derive_row(row)
    save(row)
    process()
    assert row_n1()["State"] == "processed"
    data = json.loads(descriptor.read_text())
    assert data["description"] == "Russian edition" and data["file"] == f"{STEM}.pdf"
    assert ia.patches == [(ID, {"description": "Russian edition"})]


def test_correction_never_sends_the_collection(ia, configured):
    """IA's curators move items (here into `manuals`); a patch that tried to put
    `opensource` back would be refused outright."""
    row = nikon("archived", ArchiveId=ID, ArchiveThumbnail="2026-11-20")
    live = {**pl.build_ia_metadata(row), "collection": ["manuals_contributions", "manuals"],
            "mediatype": "texts"}
    ia.add(ID, f"{STEM}.pdf", 10, thumb=True, metadata=live)
    row.update(State="corrected", TitleOverride="Nikon F3 Repair Manual (Russian)")
    pl.derive_row(row)
    save(row)
    process()
    assert ia.patches == [(ID, {"title": "Nikon F3 Repair Manual (Russian)"})]


def test_site_is_left_alone_when_ia_refuses_the_correction(ia, configured, monkeypatch, capsys):
    row = nikon("processed", ArchiveId=ID, ArchiveThumbnail="2026-11-20",
                RepoUpdated="2026-11-21")
    ia.add(ID, f"{STEM}.pdf", 10, thumb=True, metadata=pl.build_ia_metadata(row))
    descriptor = configured / "site/_data/ia" / f"{STEM}.json"
    descriptor.parent.mkdir(parents=True, exist_ok=True)
    original = json.dumps({"identifier": ID, "title": row["Title"],
                           "description": row["Description"]})
    descriptor.write_text(original)
    row.update(State="corrected", TitleOverride="New title")
    pl.derive_row(row)
    save(row)

    accept = archive.send_patch
    monkeypatch.setattr(archive, "send_patch", lambda identifier, patch: (_ for _ in ()).throw(
        RuntimeError("HTTP 400: refused")))
    process()
    assert descriptor.read_text() == original and row_n1()["State"] == "corrected"

    monkeypatch.setattr(archive, "send_patch", accept)          # IA takes it this time
    capsys.readouterr()
    process()
    assert json.loads(descriptor.read_text())["title"] == "New title"
    assert "site: site/_data/ia/" in capsys.readouterr().out
    assert row_n1()["State"] == "processed"


def test_failed_correction_stays_corrected(ia, configured):
    row = nikon("corrected", ArchiveId=ID, RepoUpdated="2026-11-21")   # no descriptor on disk
    ia.add(ID, f"{STEM}.pdf", 10, thumb=True)
    save(row)
    process()
    assert row_n1()["State"] == "corrected" and ia.patches == []


@pytest.mark.parametrize("dates,state", [({}, "uploaded"),
                                         ({"ArchiveThumbnail": "d"}, "archived"),
                                         ({"ArchiveThumbnail": "d", "RepoUpdated": "d"},
                                          "processed")])
def test_settled_state_follows_the_dates(dates, state):
    assert archive.settled_state(make_row("x", "x.pdf", "ready", **dates)) == state


# -- adopt ------------------------------------------------------------------------

def test_adopt_records_an_unrecorded_upload_instead_of_reuploading(ia, configured):
    row = nikon()
    save(row)
    path = stage_file(row)
    ia.add(ID, f"{STEM}.pdf", os.path.getsize(path), thumb=False)
    process("--adopt")
    r = row_n1()
    assert (r["State"], r["ArchiveId"]) == ("uploaded", ID) and ia.uploads == []


# -- reconcile ----------------------------------------------------------------------

def test_reconcile_leaves_rows_on_ia_alone(ia, configured):
    row = nikon("uploaded", ArchiveId=ID, OutputPath="cameras/old/" + STEM + ".pdf")
    save(row)
    process()
    assert row_n1()["OutputPath"] == "cameras/old/" + STEM + ".pdf"


# -- config and arguments -------------------------------------------------------------

def test_no_repo_anywhere_is_refused(ia, capsys):
    save(nikon())
    assert process() == 1
    assert "repo_path" in capsys.readouterr().out


def test_repo_flag_wins_over_config(ia, configured, tmp_path, capsys):
    save(nikon("guessed"))
    assert process("--repo", str(tmp_path / "nowhere")) == 1
    assert "doesn't look like" in capsys.readouterr().out


def test_relative_repo_path_is_relative_to_the_library(monkeypatch, tmp_path):
    monkeypatch.setattr(pl, "MANUALS_ROOT", str(tmp_path))
    with open(config.CONFIG_PATH, "w") as fh:
        json.dump({"repo_path": "../site-repo"}, fh)
    assert config.repo_root() == str(tmp_path.parent / "site-repo")


def test_bad_config_is_reported(ia, capsys):
    with open(config.CONFIG_PATH, "w") as fh:
        fh.write("{nope")
    assert process() == 1
    assert "not valid JSON" in capsys.readouterr().out


def test_missing_credentials_stop_before_anything(ia, configured, monkeypatch, capsys):
    monkeypatch.setattr(pl, "ia_credentials_ok", lambda: (False, "run `ia configure`"))
    row = nikon()
    save(row)
    assert process() == 1
    assert row_n1()["State"] == "ready" and "ia configure" in capsys.readouterr().out


def test_scan_runs_first_unless_told_not_to(ia, configured, monkeypatch):
    calls = []
    monkeypatch.setattr(pl, "cmd_scan", lambda a: calls.append(a.no_fingerprint))
    save(nikon("guessed"))
    pl._STORE = None
    with pytest.raises(SystemExit):
        pl.main(["process", "--no-fingerprint"])
    assert calls == [True]
    process()                                  # --no-scan
    assert calls == [True]


# -- status lines -------------------------------------------------------------------

def test_status_lines_only_with_the_flag(ia, configured, capsys):
    row = nikon()
    save(row)
    stage_file(row)
    process()
    assert progress.PREFIX not in capsys.readouterr().out
    row = nikon(Model="FM2")
    row["FileID"] = "n2"
    save(row)
    stage_file(row)
    process("--status-lines")
    statuses = [progress.parse(line) for line in capsys.readouterr().out.splitlines()]
    statuses = [s for s in statuses if s]
    texts = [s["text"] for s in statuses]
    assert "Uploading 1 of 1: nikon-fm2-repair-manual.pdf — uploading" in texts
    assert statuses[-1]["stage"] == "done"


def test_describe_and_parse():
    assert progress.describe({"label": "Uploading", "n": 2, "of": 5, "file": "a.pdf",
                              "step": "tagging"}) == "Uploading 2 of 5: a.pdf — tagging"
    assert progress.describe({"label": "Finished"}) == "Finished"
    assert progress.parse("plain log line") is None
    assert progress.parse(progress.PREFIX + "{broken") is None
    assert progress.parse(progress.PREFIX + '{"stage": "x"}') == {"stage": "x"}
