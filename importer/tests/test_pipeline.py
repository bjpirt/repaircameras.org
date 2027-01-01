"""pipeline/: `process` moving rows ready → uploaded → processed, with
corrections, adopt, rederive, config and status lines. The Internet Archive is a
fake (FakeIA), and tagging just copies the file — pikepdf isn't under test."""

import json
import os
import shutil
import threading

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
        self.listing = True       # False: IA shows no items yet, as just after an upload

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
        data = ia.items.get(identifier) if ia.listing else None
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
    (root / "site" / "_data" / "covers").mkdir(parents=True)
    (root / "data" / "products").mkdir(parents=True)
    (root / "data" / "series").mkdir()
    return root


def product_record(repo, product_id, model="F3"):
    path = repo / "data" / "products" / f"{product_id}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"---\nmodel: {model}\nproductType: film-cameras\n---\n")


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

def test_a_row_is_published_in_the_run_that_uploads_it(ia, configured, capsys):
    row = nikon()
    save(row)
    path = stage_file(row)
    ia.listing = False                        # IA has the bytes but lists nothing yet

    assert process() == 0
    r = row_n1()
    assert (r["State"], r["ArchiveId"]) == ("processed", ID)
    assert r["ArchiveUploaded"] and r["RepoUpdated"] and not r["ArchiveVerified"]
    assert r["ArchiveSize"] == str(os.path.getsize(path))
    assert f"{ID}  [missing]" in capsys.readouterr().out

    ia.listing = True
    assert process() == 0                     # a later run sees it listed
    r = row_n1()
    assert r["State"] == "processed" and r["ArchiveVerified"] and not r["ArchiveThumbnail"]
    assert not (configured / "site/_data/ia").exists()     # no descriptor or IA thumbnail
    assert ia.uploads == [ID]                 # never uploaded twice

    capsys.readouterr()
    process()
    assert "IA lists every published file" in capsys.readouterr().out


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
    assert lib["u2"]["State"] == "processed"   # checked despite the limit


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


def test_no_upload_links_finished_items_but_uploads_nothing(ia, configured):
    rows = [nikon(), make_row("u2", "u.pdf", "uploaded", ArchiveId="repaircameras-x",
                              OutputPath="cameras/nikon/x.pdf")]
    ia.add("repaircameras-x", "x.pdf", 10, thumb=True)
    save(*rows)
    stage_file(rows[0])
    process("--no-upload")
    lib = read_library()
    assert ia.uploads == [] and lib["n1"]["State"] == "ready"
    assert lib["u2"]["State"] == "processed"


def test_no_upload_and_skip_upload_refused_together(ia, configured, capsys):
    save(nikon())
    assert process("--no-upload", "--skip-upload") == 1
    assert "don't go together" in capsys.readouterr().out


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


# -- compressing the next file while this one uploads ------------------------------

def raw_rows(*models):
    """Ready rows with only a raw scan, so each has to be compressed first."""
    rows = []
    for i, model in enumerate(models, 1):
        row = nikon(Model=model)
        row["FileID"], row["RawPath"] = f"n{i}", f"n{i}.pdf"
        pl.derive_row(row)
        with open(os.path.join(pl.INCOMING, row["RawPath"]), "wb") as fh:
            fh.write(b"%PDF-1.4 raw " + model.encode())
        rows.append(row)
    save(*rows)
    return rows


class Calls(list):
    hook = None          # called with each source before it's "compressed"


@pytest.fixture
def compressor(monkeypatch):
    """A fake pdfcompress recording which raw scans it compressed, on which thread."""
    calls = Calls()
    monkeypatch.setattr(pl, "find_pdfcompress", lambda: ("pdfcompress", ""))

    def fake_compress(exe, src, dst, opts, verbose=False):
        calls.append((os.path.basename(src), threading.current_thread()))
        if calls.hook:
            calls.hook(src)
        print(f"        compressing {os.path.basename(src)}")
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(src, dst)
        return os.path.getsize(dst)
    monkeypatch.setattr(pl, "compress_to", fake_compress)
    return calls


def test_the_next_file_compresses_while_this_one_uploads(ia, configured, compressor, monkeypatch):
    raw_rows("F3", "FM2")
    second_started = threading.Event()
    compressor.hook = lambda src: src.endswith("n2.pdf") and second_started.set()
    real_upload = ia.upload

    def upload(path, identifier, metadata):
        if identifier.endswith("f3-repair-manual"):
            # Without the overlap the second file can't start until this returns.
            assert second_started.wait(5), "the next file wasn't compressed during the upload"
        return real_upload(path, identifier, metadata)
    monkeypatch.setattr(pl, "upload_to_archive", upload)

    assert process() == 0
    assert [name for name, _ in compressor] == ["n1.pdf", "n2.pdf"]
    assert all(t is not threading.main_thread() for _, t in compressor)
    lib = read_library()
    assert ia.uploads == ["repaircameras-nikon-f3-repair-manual",
                          "repaircameras-nikon-fm2-repair-manual"]
    assert lib["n1"]["ArchiveId"] and lib["n2"]["ArchiveId"]


def test_the_report_reads_one_file_at_a_time(ia, configured, compressor, capsys):
    raw_rows("F3", "FM2")
    process()
    out = capsys.readouterr().out
    order = [out.index(text) for text in (
        "n1.pdf (raw — compressing)", "compressing n1.pdf", "uploaded: https://archive.org/details/repaircameras-nikon-f3",
        "n2.pdf (raw — compressing)", "compressing n2.pdf", "uploaded: https://archive.org/details/repaircameras-nikon-fm2")]
    assert order == sorted(order)
    assert "2 compressed, 2 uploaded" in out


def test_a_file_prepared_ahead_is_kept_when_the_run_stops(ia, configured, compressor, capsys,
                                                          monkeypatch):
    raw_rows("F3", "FM2", "FE")

    def spam(path, identifier, metadata):
        raise RuntimeError("Your upload appears to be spam")
    monkeypatch.setattr(pl, "upload_to_archive", spam)
    process()
    out = capsys.readouterr().out
    assert "flagged this account's upload rate as spam" in out
    assert "(prepared ahead; uploads next run)" in out
    # The first file and the one prepared ahead; never the third.
    assert [name for name, _ in compressor] == ["n1.pdf", "n2.pdf"]
    lib = read_library()
    assert not any(lib[i]["ArchiveId"] for i in ("n1", "n2", "n3"))

    compressor.clear()
    monkeypatch.setattr(pl, "upload_to_archive", ia.upload)
    process()
    assert [name for name, _ in compressor] == ["n3.pdf"]      # the others were staged
    assert len(ia.uploads) == 3


def test_limit_compresses_nothing_past_the_batch(ia, configured, compressor):
    raw_rows("F3", "FM2", "FE")
    process("--limit", "2")
    assert [name for name, _ in compressor] == ["n1.pdf", "n2.pdf"]
    assert len(ia.uploads) == 2


def test_a_failed_compression_ahead_doesnt_stop_the_others(ia, configured, compressor, capsys):
    raw_rows("F3", "FM2", "FE")

    def fail_second(src):
        if src.endswith("n2.pdf"):
            raise RuntimeError("encrypted")
    compressor.hook = fail_second
    process()
    out = capsys.readouterr().out
    assert "COMPRESSION FAILED" in out and "encrypted" in out
    lib = read_library()
    assert lib["n1"]["ArchiveId"] and lib["n3"]["ArchiveId"] and not lib["n2"]["ArchiveId"]
    assert "1 failed" in out


def test_verbose_prepares_each_file_in_turn(ia, configured, compressor):
    raw_rows("F3", "FM2")
    process("--verbose")
    assert [t for _, t in compressor] == [threading.main_thread()] * 2
    assert len(ia.uploads) == 2


def statuses(out):
    return [s["text"] for s in map(progress.parse, out.splitlines()) if s]


def test_the_progress_line_shows_the_file_compressing_next(ia, configured, compressor,
                                                           monkeypatch, capsys):
    raw_rows("F3", "FM2")
    uploaded = threading.Event()
    # Hold the second compression until the first upload is under way, so the
    # line is sure to catch it still running.
    compressor.hook = lambda src: src.endswith("n2.pdf") and uploaded.wait(5)
    real_upload = ia.upload

    def upload(path, identifier, metadata):
        uploaded.set()
        return real_upload(path, identifier, metadata)
    monkeypatch.setattr(pl, "upload_to_archive", upload)

    process("--status-lines")
    texts = statuses(capsys.readouterr().out)
    assert ("Uploading 1 of 2: nikon-f3-repair-manual.pdf — uploading · "
            "compressing next: nikon-fm2-repair-manual.pdf") in texts
    # Once it's that file's turn, the line is about it alone.
    second = [t for t in texts if t.startswith("Uploading 2 of 2")]
    assert second and not any("next" in t for t in second)


def test_the_progress_line_names_no_next_file_when_nothing_runs_ahead(ia, configured,
                                                                      compressor, capsys):
    raw_rows("F3", "FM2")
    process("--status-lines", "--verbose")
    assert not any("compressing next" in t for t in statuses(capsys.readouterr().out))


def test_stdout_is_restored_after_the_stage(ia, configured, compressor):
    import sys
    before = sys.stdout
    raw_rows("F3")
    process()
    assert sys.stdout is before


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

def linked_row(**kw):
    """On the site, its file not yet seen listed by IA."""
    return nikon("processed", **{"ArchiveId": ID, "ArchiveUploaded": "2026-11-20",
                                 "RepoUpdated": "2026-11-20", **kw})


def test_check_stamps_a_listed_file_without_waiting_for_a_thumbnail(ia, configured):
    save(linked_row())
    ia.add(ID, f"{STEM}.pdf", 10)
    process()
    assert row_n1()["State"] == "processed" and row_n1()["ArchiveVerified"]
    assert ia.derives == []


def test_check_reports_a_file_ia_hasnt_listed_and_leaves_it_published(ia, configured, capsys):
    save(linked_row())
    ia.add(ID, f"{STEM}.pdf", 10)
    ia.items[ID]["files"].clear()
    process()
    out = capsys.readouterr().out
    assert row_n1()["State"] == "processed" and not row_n1()["ArchiveVerified"]
    assert "[pending]" in out and "uploaded 2026-11-20" in out


def test_check_says_when_the_item_holds_another_name(ia, configured, capsys):
    save(linked_row())
    ia.add(ID, "nikon-f3-guide.pdf", 10)
    process()
    assert not row_n1()["ArchiveVerified"]
    assert "correct the row to rename" in capsys.readouterr().out


def test_check_skips_what_is_already_verified(ia, configured, capsys):
    save(linked_row(ArchiveVerified="2026-11-21"))        # IA would say it's missing
    process()
    assert "missing" not in capsys.readouterr().out


def test_dry_run_check_writes_no_note(ia, configured):
    save(linked_row(ArchiveUploaded="2026-01-01"))
    before = read_library()
    process("--dry-run")
    assert read_library() == before


def test_rederive_only_when_asked_and_nothing_queued(ia, configured):
    save(linked_row(ArchiveVerified="2026-11-21"))
    ia.add(ID, f"{STEM}.pdf", 10)
    ia.items[ID]["tasks"] = {"queued": 1}
    process("--rederive", "--only", ID)
    assert ia.derives == []                   # a task is already queued
    ia.items[ID]["tasks"] = {}
    process("--rederive", "--only", ID)
    assert ia.derives == [(ID, "*")]          # completed without a thumbnail: rebuild
    ia.items[ID]["tasks"] = {"error": 1}
    process("--rederive", "--only", ID)
    assert ia.derives[-1] == (ID, None)       # errored: plain re-run
    ia.thumbnail(ID)
    process("--rederive", "--only", ID)
    assert len(ia.derives) == 2               # it has a thumbnail: nothing to do


def test_rederive_needs_only(ia, configured, capsys):
    save(linked_row())
    assert process("--rederive") == 1
    assert "--rederive needs --only" in capsys.readouterr().out


def test_missing_item_is_noted_after_a_while(ia, configured, capsys):
    save(linked_row(ArchiveUploaded="2026-01-01"))
    process()
    r = row_n1()
    assert r["State"] == "processed" and "ia: not on IA" in r["Notes"]
    assert "--force-upload --only" in capsys.readouterr().out
    ia.add(ID, f"{STEM}.pdf", 10, thumb=True)
    process()
    assert "ia:" not in row_n1()["Notes"]


# -- corrections --------------------------------------------------------------------

def test_corrected_row_sends_only_changed_fields_and_returns(ia, configured):
    row = nikon("uploaded", ArchiveId=ID, ArchiveThumbnail="2026-11-20")
    ia.add(ID, f"{STEM}.pdf", 10, thumb=True, metadata=pl.build_ia_metadata(row))
    row.update(State="corrected", TitleOverride="Nikon F3 Repair Manual (Russian)")
    pl.derive_row(row)
    save(row)
    process()
    (identifier, patch), = ia.patches
    assert identifier == ID and patch == {"title": "Nikon F3 Repair Manual (Russian)"}
    # Back to uploaded — and then on through the link stage, since it was waiting.
    assert row_n1()["State"] == "processed" and ia.uploads == []


def test_a_correction_before_ia_lists_the_file_waits(ia, configured, capsys):
    row = linked_row()
    ia.add(ID, f"{STEM}.pdf", 10, metadata=pl.build_ia_metadata(row))
    listed = list(ia.items[ID]["files"])
    ia.items[ID]["files"].clear()
    row.update(State="corrected", TitleOverride="New title")
    pl.derive_row(row)
    save(row)
    process()
    assert row_n1()["State"] == "corrected" and ia.patches == []
    assert "IA doesn't list its PDF yet" in capsys.readouterr().out
    ia.items[ID]["files"].extend(listed)
    process()
    assert row_n1()["State"] == "processed" and len(ia.patches) == 1


def test_correcting_a_processed_row_sends_it_and_writes_nothing_to_the_site(ia, configured):
    row = nikon("processed", ArchiveId=ID, ArchiveThumbnail="2026-11-20",
                RepoUpdated="2026-11-21")
    ia.add(ID, f"{STEM}.pdf", 10, thumb=True, metadata=pl.build_ia_metadata(row))
    row.update(State="corrected", DescriptionOverride="Russian edition")
    pl.derive_row(row)
    save(row)
    process()
    assert row_n1()["State"] == "processed"
    assert ia.patches == [(ID, {"description": "Russian edition"})]
    assert os.listdir(configured / "site/_data") == ["covers"]


def test_correction_never_sends_the_collection(ia, configured):
    """IA's curators move items (here into `manuals`); a patch that tried to put
    `opensource` back would be refused outright."""
    row = nikon("uploaded", ArchiveId=ID, ArchiveThumbnail="2026-11-20")
    live = {**pl.build_ia_metadata(row), "collection": ["manuals_contributions", "manuals"],
            "mediatype": "texts"}
    ia.add(ID, f"{STEM}.pdf", 10, thumb=True, metadata=live)
    row.update(State="corrected", TitleOverride="Nikon F3 Repair Manual (Russian)")
    pl.derive_row(row)
    save(row)
    process()
    assert ia.patches == [(ID, {"title": "Nikon F3 Repair Manual (Russian)"})]


def test_a_correction_ia_refuses_stays_corrected_until_it_takes_it(ia, configured, monkeypatch):
    row = nikon("processed", ArchiveId=ID, ArchiveThumbnail="2026-11-20",
                RepoUpdated="2026-11-21")
    ia.add(ID, f"{STEM}.pdf", 10, thumb=True, metadata=pl.build_ia_metadata(row))
    row.update(State="corrected", TitleOverride="New title")
    pl.derive_row(row)
    save(row)

    accept = archive.send_patch
    monkeypatch.setattr(archive, "send_patch", lambda identifier, patch: (_ for _ in ()).throw(
        RuntimeError("HTTP 400: refused")))
    process()
    assert row_n1()["State"] == "corrected"

    monkeypatch.setattr(archive, "send_patch", accept)          # IA takes it this time
    process()
    assert row_n1()["State"] == "processed"


def test_a_correction_naming_a_product_with_no_record_waits(ia, configured, capsys):
    """The site would fail to build, so nothing goes to IA either."""
    row = nikon("processed", ArchiveId=ID, ArchiveThumbnail="2026-11-20",
                RepoUpdated="2026-11-21")
    ia.add(ID, f"{STEM}.pdf", 10, thumb=True, metadata=pl.build_ia_metadata(row))
    product_record(configured, "nikon/f3")
    row.update(State="corrected", TitleOverride="New title", Products="nikon/f3, nikon/md-4")
    pl.derive_row(row)
    save(row)
    process()
    assert row_n1()["State"] == "corrected" and ia.patches == []
    assert "nikon/md-4 listed, with no record" in capsys.readouterr().out


# -- naming a published PDF after its item (pipeline/rename.py) ---------------------

OLD = "nikon-f3-guide.pdf"
NEW = f"{STEM}.pdf"                   # the item's name: ID without its prefix


@pytest.fixture
def moves(ia, monkeypatch):
    """IA moving a file within an item: the fake renames it in place."""
    from pipeline import rename
    done = []

    def move(identifier, old, new, copied=False):
        done.append((identifier, old, new))
        files = ia.items[identifier]["files"]
        if copied:                                    # new is there already: drop old
            files[:] = [f for f in files if f["name"] != old]
        for f in files:
            if f["name"] == old:
                f["name"] = new
    monkeypatch.setattr(rename, "move_on_archive", move)
    return done


def published(configured, ia, file=OLD, size=10, **kw):
    """A processed row whose item holds `file`, with the row's OutputPath still
    naming the old file."""
    row = nikon("processed", ArchiveId=ID, ArchiveThumbnail="2026-11-20",
                RepoUpdated="2026-11-21", OutputPath=f"cameras/Nikon/{OLD}", **kw)
    ia.add(ID, file, size, thumb=True, metadata=pl.build_ia_metadata(row))
    return row


def test_a_correction_names_the_pdf_after_its_item(ia, configured, moves):
    row = published(configured, ia)
    staged = stage_file(row, b"x" * 10)
    row.update(State="corrected")                     # no Filename needed
    save(row)
    process()
    r = row_n1()
    assert moves == [(ID, OLD, NEW)]
    assert (r["State"], r["OutputPath"], r["ArchiveSize"], r["ArchiveId"]) == \
        ("processed", f"cameras/Nikon/{NEW}", "10", ID)          # only the file name changes
    assert not os.path.exists(staged)
    assert os.path.isfile(os.path.join(pl.PROCESSED, "cameras/Nikon", NEW))
    assert ia.patches == []                           # the metadata already matched


def test_a_new_filename_other_than_the_items_is_refused(ia, configured, moves, capsys):
    row = published(configured, ia)
    row.update(State="corrected", NewFilename="nikon-f3-guide-2")
    save(row)
    process()
    assert row_n1()["State"] == "corrected" and moves == [] and ia.patches == []
    assert "named after its item" in capsys.readouterr().out


def test_a_new_filename_matching_the_item_is_accepted(ia, configured, moves):
    row = published(configured, ia)
    row.update(State="corrected", NewFilename=STEM)
    save(row)
    process()
    assert moves == [(ID, OLD, NEW)] and row_n1()["State"] == "processed"


def test_an_item_already_holding_its_name_beside_another_pdf_is_refused(ia, configured, moves,
                                                                         capsys):
    row = published(configured, ia)
    ia.items[ID]["files"].append({"name": NEW, "source": "original", "size": "5"})
    row.update(State="corrected")
    save(row)
    process()
    assert row_n1()["State"] == "corrected" and moves == []
    assert "can't tell which PDF" in capsys.readouterr().out


def test_a_rename_never_takes_another_rows_path(ia, configured, moves, capsys):
    row = published(configured, ia)
    other = make_row("n2", "o.pdf", "processed", ArchiveId="repaircameras-other",
                     OutputPath=f"cameras/Nikon/{NEW}")
    row.update(State="corrected")
    save(row, other)
    process()
    assert row_n1()["State"] == "corrected" and moves == []
    out = capsys.readouterr().out
    assert "needs looking at first" in out, out


def test_a_dry_run_renames_nothing(ia, configured, moves, capsys):
    row = published(configured, ia)
    row.update(State="corrected")
    save(row)
    process("--dry-run")
    assert moves == [] and row_n1()["OutputPath"] == f"cameras/Nikon/{OLD}"
    out = capsys.readouterr().out
    assert f"would rename {OLD} -> {NEW}" in out


def test_a_correction_with_an_unchanged_new_filename_moves_nothing(ia, configured, moves):
    row = nikon("processed", ArchiveId=ID, ArchiveThumbnail="2026-11-20",
                RepoUpdated="2026-11-21", NewFilename=STEM, OutputPath=f"cameras/Nikon/{STEM}.pdf")
    ia.add(ID, f"{STEM}.pdf", 10, thumb=True, metadata=pl.build_ia_metadata(row))
    staged = stage_file(row)
    row.update(State="corrected", TitleOverride="Retitled")
    save(row)
    process()
    assert moves == [] and os.path.isfile(staged)
    assert row_n1()["OutputPath"] == f"cameras/Nikon/{STEM}.pdf"


def test_a_shared_staged_path_moves_only_the_copy_of_the_right_size(ia, configured, moves):
    row = published(configured, ia, size=10)
    staged = stage_file(row, b"y" * 7)                # another row's copy at the same path
    row.update(State="corrected")
    save(row)
    process()
    assert os.path.isfile(staged) and row_n1()["State"] == "processed"


def test_linking_refuses_an_item_whose_pdf_isnt_the_rows(ia, configured, capsys):
    save(nikon("uploaded", ArchiveId=ID, ArchiveThumbnail="2026-11-20"))
    ia.add(ID, OLD, 10, thumb=True)
    process()
    assert row_n1()["State"] == "uploaded"
    assert "correct the row to rename" in capsys.readouterr().out


def test_linking_records_the_size(ia, configured):
    save(nikon("uploaded", ArchiveId=ID, ArchiveThumbnail="2026-11-20"))
    ia.add(ID, f"{STEM}.pdf", 1234, thumb=True)
    process()
    assert (row_n1()["State"], row_n1()["ArchiveSize"]) == ("processed", "1234")


def test_linking_lists_the_products(ia, configured, capsys):
    product_record(configured, "nikon/f3")
    save(nikon("uploaded", ArchiveId=ID, ArchiveThumbnail="2026-11-20", Products="nikon/f3"))
    ia.add(ID, f"{STEM}.pdf", 10, thumb=True)
    process()
    assert row_n1()["State"] == "processed"
    assert "listed on nikon/f3" in capsys.readouterr().out


def test_linking_refuses_a_product_with_no_record(ia, configured, capsys):
    """The site's build would fail on it. A proposal isn't made while the row waits."""
    save(nikon("uploaded", ArchiveId=ID, ArchiveThumbnail="2026-11-20",
               Products="(Nikon, F3, film-cameras)", RelatedProducts="nikon/md-4"))
    ia.add(ID, f"{STEM}.pdf", 10, thumb=True)
    process()
    assert row_n1()["State"] == "uploaded"
    assert not (configured / "data/products/nikon/f3.md").exists()
    assert "nikon/md-4 listed, with no record" in capsys.readouterr().out


def test_linking_makes_a_proposal_left_on_the_row(ia, configured, capsys):
    save(nikon("uploaded", ArchiveId=ID, ArchiveThumbnail="2026-11-20",
               Products="(Nikon, F3, film-cameras)"))
    ia.add(ID, f"{STEM}.pdf", 10, thumb=True)
    process()
    assert row_n1()["State"] == "processed"
    assert (configured / "data/products/nikon/f3.md").read_text() == \
        "---\nmodel: F3\nproductType: film-cameras\n---\n\n\n"
    assert (configured / "data/makes/nikon.md").read_text() == "---\nname: Nikon\n---\n\n\n"
    assert "data/products/nikon/f3.md   (new record)" in capsys.readouterr().out
    assert row_n1()["Products"] == "nikon/f3"


def test_a_dry_run_link_writes_no_record(ia, configured, capsys):
    save(nikon("uploaded", ArchiveId=ID, ArchiveThumbnail="2026-11-20",
               Products="(Nikon, F3, film-cameras)"))
    ia.add(ID, f"{STEM}.pdf", 10, thumb=True)
    process("--dry-run")
    assert not (configured / "data/products/nikon/f3.md").exists()
    assert "data/products/nikon/f3.md   (new record)" in capsys.readouterr().out


def test_a_correction_makes_the_products_it_proposes(ia, configured, capsys):
    row = nikon("processed", ArchiveId=ID, ArchiveThumbnail="2026-11-20",
                RepoUpdated="2026-11-21", Products="nikon/f3")
    ia.add(ID, f"{STEM}.pdf", 10, thumb=True, metadata=pl.build_ia_metadata(row))
    product_record(configured, "nikon/f3")
    row.update(State="corrected", RelatedProducts="(Nikon, MD-4, camera-accessories)")
    save(row)
    process()
    assert row_n1()["State"] == "processed"
    assert row_n1()["RelatedProducts"] == "nikon/md-4"
    assert "productType: camera-accessories" in \
        (configured / "data/products/nikon/md-4.md").read_text()
    assert "write data/products/nikon/md-4.md" in capsys.readouterr().out


def test_correcting_anything_else_leaves_the_product_type(ia, configured):
    """The row may simply disagree with its product: only changing the type moves it."""
    row = nikon("processed", ArchiveId=ID, ArchiveThumbnail="2026-11-20",
                RepoUpdated="2026-11-21", Products="nikon/f3", ProductType="lenses")
    ia.add(ID, f"{STEM}.pdf", 10, thumb=True, metadata=pl.build_ia_metadata(row))
    product_record(configured, "nikon/f3")
    row.update(State="corrected", TitleOverride="Retitled")
    save(row)
    process()
    assert "productType: film-cameras" in (configured / "data/products/nikon/f3.md").read_text()


def test_linking_a_row_with_no_products_puts_it_in_the_library(ia, configured, capsys):
    row = nikon("uploaded", ArchiveId=ID, ArchiveThumbnail="2026-11-20")
    row["Products"] = ""                # its file was named before Products was cleared
    save(row)
    ia.add(ID, f"{STEM}.pdf", 10, thumb=True)
    process()
    out = capsys.readouterr().out
    assert row_n1()["State"] == "processed"
    assert "in the Library" in out and "list no product" not in out


def test_linking_an_issue_checks_its_series_has_a_record(ia, configured, capsys):
    row = nikon("uploaded", ArchiveId=ID, ArchiveThumbnail="2026-11-20",
                DocType="issue", Series="spt-journal", IssueDate="1972-0506")
    ia.add(ID, f"{STEM}.pdf", 10, thumb=True)
    row["OutputPath"] = f"publications/spt-journal/{STEM}.pdf"
    save(row)
    process()
    out = capsys.readouterr().out
    assert row_n1()["State"] == "processed"
    assert "issue of spt-journal" in out and "no data/series/spt-journal.md" in out
    assert "list no product" not in out                    # an issue is listed by its run


@pytest.mark.parametrize("dates,state", [({}, "uploaded"),
                                         ({"ArchiveThumbnail": "d"}, "uploaded"),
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
    assert (r["State"], r["ArchiveId"]) == ("processed", ID) and ia.uploads == []
    assert r["ArchiveVerified"] and r["ArchiveSize"] == str(os.path.getsize(path))


# -- reconcile ----------------------------------------------------------------------

def test_reconcile_leaves_rows_on_ia_alone(ia, configured):
    row = nikon("uploaded", ArchiveId=ID, OutputPath="cameras/old/" + STEM + ".pdf")
    save(row)
    process()
    assert row_n1()["OutputPath"] == "cameras/old/" + STEM + ".pdf"


@pytest.mark.parametrize("state", ["duplicate", "error", "out-of-scope", "multifile", "withdrawn"])
def test_reconcile_leaves_set_aside_rows_alone(ia, configured, state):
    row = nikon(state, OutputPath=f"cameras/Nikon/{STEM}.pdf")
    save(row)
    process()
    assert row_n1()["OutputPath"] == f"cameras/Nikon/{STEM}.pdf"


def test_reconcile_never_takes_another_rows_staged_file(ia, configured):
    published = nikon("processed", ArchiveId=ID, RepoUpdated="d", ArchiveThumbnail="d",
                      OutputPath=f"cameras/Nikon/{STEM}.pdf")
    published["FileID"] = "p1"
    staged = stage_file(published)
    ready = nikon("ready", OutputPath=f"old/Nikon/{STEM}.pdf")     # same name, stale path
    save(published, ready)
    process("--skip-upload")
    assert os.path.isfile(staged)
    assert row_n1()["OutputPath"] == f"film-cameras/Nikon/{STEM}.pdf"


def test_reconcile_moves_a_ready_rows_own_staged_file(ia, configured):
    ready = nikon("ready", OutputPath=f"old/Nikon/{STEM}.pdf")
    stage_file(ready)
    save(ready)
    process("--skip-upload")
    assert os.path.isfile(os.path.join(pl.PROCESSED, f"film-cameras/Nikon/{STEM}.pdf"))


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
    monkeypatch.setattr(pl, "cmd_scan", lambda a, status=None: calls.append(a.no_fingerprint))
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
    assert progress.describe({"label": "Uploading", "n": 1, "of": 2, "file": "a.pdf",
                              "step": "uploading", "next": "compressing next: b.pdf"}) \
        == "Uploading 1 of 2: a.pdf — uploading · compressing next: b.pdf"
    assert progress.parse("plain log line") is None
    assert progress.parse(progress.PREFIX + "{broken") is None
    assert progress.parse(progress.PREFIX + '{"stage": "x"}') == {"stage": "x"}


@pytest.fixture
def ia_session(monkeypatch):
    """internetarchive's session, recording each request it's asked to send."""
    import internetarchive
    sent = []

    class File:
        metadata = {"source": "original"}

    class Item:
        def get_file(self, name):
            return File()

    class Session:
        protocol, access_key, secret_key = "https:", "k", "s"

        def get_item(self, identifier):
            return Item()

        def prepare_request(self, request):
            return request.prepare()

        def send(self, prepared, timeout=None):
            sent.append((prepared, timeout))
            return Response(200 if prepared.method == "PUT" else 204)

    monkeypatch.setattr(internetarchive, "get_session", lambda: Session())
    return sent


def test_moving_a_file_copies_it_within_the_item_then_deletes_the_old(ia_session):
    from pipeline import rename
    rename.move_on_archive(ID, "old name.pdf", "new.pdf")
    (copy, t1), (delete, t2) = ia_session
    assert copy.method == "PUT"
    assert copy.url == f"https://s3.us.archive.org/{ID}/new.pdf"
    assert copy.headers["x-amz-copy-source"] == f"/{ID}/old%20name.pdf"
    assert copy.headers["x-amz-metadata-directive"] == "COPY"
    assert delete.method == "DELETE"
    assert delete.url == f"https://s3.us.archive.org/{ID}/old%20name.pdf"
    assert delete.headers["x-archive-cascade-delete"] == "1"
    assert delete.headers["x-archive-keep-old-version"] == "1"
    assert t1 == t2 == rename.TIMEOUT                 # never waits for ever


def test_finishing_a_cut_short_move_only_deletes(ia_session):
    from pipeline import rename
    rename.move_on_archive(ID, "old.pdf", "new.pdf", copied=True)
    assert [p.method for p, _ in ia_session] == ["DELETE"]


def test_a_move_cut_short_is_finished_by_the_next_run(ia, configured, moves, capsys):
    row = published(configured, ia)
    ia.items[ID]["files"].append({"name": NEW, "source": "original", "size": "10"})
    row.update(State="corrected")
    save(row)
    process()
    assert moves == [(ID, OLD, NEW)] and row_n1()["State"] == "processed"
    assert f"finish renaming {OLD} -> {NEW}" in capsys.readouterr().out


# -- consistency (the last stage) -----------------------------------------------------

def consistent(configured, **kw):
    """A published row whose staged copy, cover and products agree with it."""
    row = nikon("processed", ArchiveId=ID, ArchiveThumbnail="d", RepoUpdated="d",
                OutputPath=f"cameras/Nikon/{STEM}.pdf", ArchiveSize="10",
                **{"Products": "nikon/f3", **kw})
    stage_file(row, b"x" * 10)
    (configured / "site/_data/covers" / f"{STEM}.jpg").write_bytes(b"jpeg")
    product_record(configured, "nikon/f3")
    return row


def test_consistency_passes_when_everything_agrees(ia, configured, capsys):
    save(consistent(configured))
    process()
    assert "every published row, staged copy, picture and product agree" in \
        capsys.readouterr().out


def test_consistency_reports_a_pdf_not_named_after_its_item(ia, configured, capsys):
    row = consistent(configured)
    row["OutputPath"] = f"cameras/Nikon/{OLD}"
    stage_file(row, b"x" * 10)
    save(row)
    process()
    assert f"PDF is {OLD}, not {STEM}.pdf" in capsys.readouterr().out


def test_consistency_reports_a_staged_copy_that_isnt_the_upload(ia, configured, capsys):
    row = consistent(configured)
    stage_file(row, b"x" * 7)
    save(row)
    process()
    assert "staged copy is 7 bytes, the item's 10" in capsys.readouterr().out


def test_consistency_reports_a_missing_staged_copy_and_cover(ia, configured, capsys):
    row = consistent(configured)
    os.remove(pl.resolve_output_path(row))
    (configured / "site/_data/covers" / f"{STEM}.jpg").unlink()
    save(row)
    process()
    out = capsys.readouterr().out
    assert "no staged copy" in out and f"no cover site/_data/covers/{STEM}.jpg" in out


def test_consistency_reports_a_product_with_no_record(ia, configured, capsys):
    save(consistent(configured, Products="nikon/f3, nikon/md-4"))
    process()
    assert "lists nikon/md-4, which has no record" in capsys.readouterr().out


def test_consistency_reports_proposals(ia, configured, capsys):
    save(consistent(configured, RelatedProducts="(Nikon, MD-4, camera-accessories)"))
    process()
    out = capsys.readouterr().out
    assert "proposes (Nikon, MD-4, camera-accessories), which has no record yet" in out


def test_consistency_reports_two_published_rows_on_one_path(ia, configured, capsys):
    row = consistent(configured)
    other = make_row("n2", "o.pdf", "processed", ArchiveId="repaircameras-other",
                     OutputPath=row["OutputPath"], ArchiveSize="10")
    save(row, other)
    process()
    assert "is also repaircameras-other's" in capsys.readouterr().out
