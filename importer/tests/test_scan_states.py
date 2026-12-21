"""scan's treatment of the guessed and later states: derived, never re-identified, prunable."""

import os

import process_library as pl
from conftest import read_library


def scan():
    try:
        pl.main(["scan", "--no-fingerprint"])
    except SystemExit as e:
        assert e.code == 0


def row_for(ids, raw_path):
    return read_library()[ids[raw_path]]


def test_identified_key_columns_not_reidentified(raw_pdfs):
    # canon_camera_ae1 would identify the AE-1; Claude said otherwise.
    fid = raw_pdfs["found/canon_camera_ae1.pdf"]
    rows = pl.load_library()
    row = next(r for r in rows if r["FileID"] == fid)
    row["Products"] = "(Canon, AE-1 Program, film-cameras)"
    row["DocType"] = ""                 # even a blank isn't filled for guessed rows
    pl.save_library(rows)
    pl._STORE = None
    scan()
    row = row_for(raw_pdfs, "found/canon_camera_ae1.pdf")
    assert row["State"] == "guessed"
    assert row["Products"] == "(Canon, AE-1 Program, film-cameras)"
    assert row["DocType"] == ""


def test_guessed_derived_columns_follow_key_edits(raw_pdfs):
    fid = raw_pdfs["found/olympus_om1.pdf"]
    rows = pl.load_library()
    row = next(r for r in rows if r["FileID"] == fid)
    row["Products"] = "(Olympus, OM-1n, film-cameras)"
    pl.save_library(rows)
    pl._STORE = None
    scan()
    assert row_for(raw_pdfs, "found/olympus_om1.pdf")["Title"] == "Olympus OM-1n Repair Manual"


def test_ready_rows_stay_frozen(raw_pdfs):
    before = row_for(raw_pdfs, "s3/Leica-M3-Service.pdf")
    scan()
    assert row_for(raw_pdfs, "s3/Leica-M3-Service.pdf") == before
    assert before["Description"] == "Hand-written description"


def test_new_rows_still_identified_and_derived(raw_pdfs):
    scan()
    row = row_for(raw_pdfs, "s3/Nikon-F3-Repair.pdf")
    assert row["State"] == "new"
    assert row["Title"] == "Nikon F3 Repair Manual"


def test_guessed_row_pruned_when_file_removed(raw_pdfs):
    os.unlink(os.path.join(pl.INCOMING, "found/minolta_x700.pdf"))
    scan()
    rows = read_library()
    assert raw_pdfs["found/minolta_x700.pdf"] not in rows
    assert raw_pdfs["s3/Kodak-Retina-IIIc.pdf"] in rows    # processed rows are kept


def test_later_rows_derived_but_never_reidentified(raw_pdfs):
    fid = raw_pdfs["found/canon_camera_ae1.pdf"]
    rows = pl.load_library()
    row = next(r for r in rows if r["FileID"] == fid)
    row.update(State="later", Products="(Canon, AE-1 Program, film-cameras)")
    pl.save_library(rows)
    pl._STORE = None
    scan()
    row = row_for(raw_pdfs, "found/canon_camera_ae1.pdf")
    assert (row["State"], row["Products"]) == ("later", "(Canon, AE-1 Program, film-cameras)")
    assert row["Title"] == "Canon AE-1 Program Service Manual"    # derived from the edit


def test_withdrawn_row_kept_when_file_removed(raw_pdfs):
    from library_store import LibraryStore
    fid = raw_pdfs["s3/Kodak-Retina-IIIc.pdf"]
    store = LibraryStore(pl.LIBRARY_PATH, pl.COLUMNS)
    rows = store.load()
    next(r for r in rows if r["FileID"] == fid)["State"] = "withdrawn"
    store.save(rows)
    pl._STORE = None
    os.unlink(os.path.join(pl.INCOMING, "s3/Kodak-Retina-IIIc.pdf"))
    scan()
    row = read_library()[fid]
    assert row["State"] == "withdrawn"
    assert "raw removed from incoming" in row["Notes"]


# -- status lines (the app's Scan for new files button) ---------------------------

def statuses(out: str) -> list:
    from pipeline import progress
    return [s for s in map(progress.parse, out.splitlines()) if s]


def test_status_lines_only_with_the_flag(raw_pdfs, capsys):
    scan()
    assert statuses(capsys.readouterr().out) == []
    try:
        pl.main(["scan", "--no-fingerprint", "--status-lines"])
    except SystemExit as e:
        assert e.code == 0
    found = statuses(capsys.readouterr().out)
    total = len(raw_pdfs)
    assert found[0]["text"] == "Scanning raw-files/"
    assert found[0]["of"] == total
    files = [s for s in found if s["stage"] == "scan" and s["n"]]
    assert [s["n"] for s in files] == list(range(1, total + 1))
    assert files[0]["text"].startswith(f"Scanning raw-files/ 1 of {total}: ")
    assert found[-1] == {**found[-1], "stage": "done", "text": "Finished"}


def test_a_callers_status_lines_carry_on_after_the_scan(raw_pdfs, capsys):
    # process passes its own: the scan is one stage of its run, so no "Finished".
    import argparse
    from pipeline.progress import Progress
    pl.cmd_scan(argparse.Namespace(force_refresh=False, no_prune=False, no_fingerprint=True,
                                   settle_duplicates=False, dry_run=False, prefer=None),
                status=Progress(enabled=True))
    found = statuses(capsys.readouterr().out)
    assert found and all(s["stage"] == "scan" for s in found)


def test_backup_only_with_the_flag(raw_pdfs, isolate_paths):
    backups = isolate_paths["BACKUP_DIR"]
    listed = lambda: sorted(p.name for p in backups.glob("*.json")) if backups.exists() else []
    scan()
    assert listed() == []
    try:
        pl.main(["scan", "--no-fingerprint", "--backup"])
    except SystemExit as e:
        assert e.code == 0
    assert len(listed()) == 1 and listed()[0].endswith("-scan.json")
