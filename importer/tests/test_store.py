"""library_store: format, merge-on-save, atomicity and concurrency."""

import json
import multiprocessing
import os

import pytest

import process_library as pl
from library_store import Conflict, LibraryStore, merge

COLS = ["FileID", "State", "Model", "Notes"]


def row(fid, **kw):
    r = {c: "" for c in COLS}
    r.update(FileID=fid, **kw)
    return r


@pytest.fixture
def store(tmp_path):
    return LibraryStore(str(tmp_path / "lib.json"), COLS)


def seed(store, rows):
    store.load()
    store.save(rows)
    return LibraryStore(store.path, store.columns)


# --------------------------------------------------------------------------- #
# Format
# --------------------------------------------------------------------------- #

def test_round_trip(store):
    rows = [row("b", State="new", Model="F3"), row("a", State="ready")]
    s = seed(store, rows)
    assert sorted(s.load(), key=lambda r: r["FileID"]) == sorted(rows, key=lambda r: r["FileID"])


def test_output_is_deterministic_and_diffable(store):
    s = seed(store, [row("b", Model="F3"), row("a", Model=None)])
    text = open(store.path, encoding="utf-8").read()
    data = json.loads(text)
    assert [r["FileID"] for r in data] == ["a", "b"]           # sorted by id
    assert list(data[0]) == COLS                              # column order
    assert data[0]["Model"] == ""                             # None -> ""
    assert text.endswith("\n")
    assert '\n  "Model": "F3"' in text or '"Model": "F3",\n' in text  # one field per line
    s.save(s.load())
    assert open(store.path, encoding="utf-8").read() == text  # re-save is byte-identical


def test_values_become_strings_and_unknown_keys_drop(store):
    s = seed(store, [{"FileID": "a", "Model": 7, "Bogus": "x"}])
    (r,) = s.load()
    assert r == {"FileID": "a", "State": "", "Model": "7", "Notes": ""}


def test_non_ascii_kept_readable(store):
    seed(store, [row("a", Model="Voigtländer")])
    assert "Voigtländer" in open(store.path, encoding="utf-8").read()


def test_file_mode_is_normal_and_preserved(store):
    seed(store, [row("a")])
    assert os.stat(store.path).st_mode & 0o777 != 0o600
    os.chmod(store.path, 0o640)
    s = LibraryStore(store.path, COLS)
    rows = s.load()
    rows[0]["Model"] = "x"
    s.save(rows)
    assert os.stat(store.path).st_mode & 0o777 == 0o640


def test_missing_file_loads_empty(store):
    assert store.load() == []


def test_reads_are_cached_until_the_file_changes(store, monkeypatch):
    s = seed(store, [row("a", Model="F3")])
    s.load()
    opened = []
    real_open = open
    monkeypatch.setattr("builtins.open", lambda *a, **k: opened.append(a[0]) or real_open(*a, **k))
    first = s.load()
    first[0]["Model"] = "changed in memory"               # a copy: the cache is untouched
    assert s.load()[0]["Model"] == "F3" and opened == []

    other = LibraryStore(store.path, store.columns)       # another writer saves
    other.load()
    other.save([row("a", Model="F2")])
    assert s.load()[0]["Model"] == "F2"


def test_a_file_rewritten_in_place_is_read_again(store):
    s = seed(store, [row("a", Model="F3")])
    s.load()
    with open(store.path, "w", encoding="utf-8") as f:   # same inode, by hand
        json.dump([row("a", Model="FM")], f)
    assert s.load()[0]["Model"] == "FM"


def test_rejects_duplicate_or_blank_ids(store):
    store.load()
    with pytest.raises(ValueError):
        store.save([row("a"), row("a")])
    with pytest.raises(ValueError):
        store.save([row("")])


# --------------------------------------------------------------------------- #
# Merge (pure)
# --------------------------------------------------------------------------- #

def by_id(*rows):
    return {r["FileID"]: r for r in rows}


def test_merge_keeps_other_writers_changes():
    base = by_id(row("a", Model="x"), row("b", Model="y"))
    ours = by_id(row("a", Model="OURS"), row("b", Model="y"))
    disk = by_id(row("a", Model="x"), row("b", Model="THEIRS"))
    result = by_id(*merge(base, ours, disk).rows)
    assert result["a"]["Model"] == "OURS"
    assert result["b"]["Model"] == "THEIRS"


def test_merge_different_fields_same_row():
    base = by_id(row("a", Model="x", Notes=""))
    ours = by_id(row("a", Model="OURS", Notes=""))
    disk = by_id(row("a", Model="x", Notes="theirs"))
    (r,) = merge(base, ours, disk).rows
    assert (r["Model"], r["Notes"]) == ("OURS", "theirs")


def test_merge_same_field_conflict_ours_wins_and_is_reported():
    base = by_id(row("a", Model="x"))
    result = merge(base, by_id(row("a", Model="OURS")), by_id(row("a", Model="THEIRS")))
    assert result.rows[0]["Model"] == "OURS"
    assert result.conflicts == [Conflict("a", "Model", "THEIRS", "OURS")]


def test_merge_same_change_both_sides_is_not_a_conflict():
    base = by_id(row("a", Model="x"))
    result = merge(base, by_id(row("a", Model="y")), by_id(row("a", Model="y")))
    assert result.conflicts == []


def test_merge_additions_and_deletions():
    base = by_id(row("a"), row("b"))
    ours = by_id(row("a"), row("new-ours"))          # we deleted b, added new-ours
    disk = by_id(row("a"), row("b"), row("new-theirs"))
    ids = {r["FileID"] for r in merge(base, ours, disk).rows}
    assert ids == {"a", "new-ours", "new-theirs"}


def test_merge_respects_other_deletion_unless_we_edited():
    base = by_id(row("a"), row("b"))
    ours = by_id(row("a"), row("b", Model="edited"))
    disk = by_id()                                    # someone removed both
    ids = {r["FileID"] for r in merge(base, ours, disk).rows}
    assert ids == {"b"}


# --------------------------------------------------------------------------- #
# Store-level merge-on-save
# --------------------------------------------------------------------------- #

def test_two_loaders_editing_different_rows_both_persist(store):
    seed(store, [row("a"), row("b")])
    one, two = LibraryStore(store.path, COLS), LibraryStore(store.path, COLS)
    rows1, rows2 = one.load(), two.load()
    rows1[0]["Model"] = "from-one"
    rows2[1]["Model"] = "from-two"
    one.save(rows1)
    two.save(rows2)
    got = {r["FileID"]: r["Model"] for r in LibraryStore(store.path, COLS).load()}
    assert got == {"a": "from-one", "b": "from-two"}


def test_repeated_saves_only_apply_changes_since_last_save(store):
    seed(store, [row("a"), row("b")])
    long_runner, other = LibraryStore(store.path, COLS), LibraryStore(store.path, COLS)
    rows = long_runner.load()
    rows[0]["Model"] = "step1"
    long_runner.save(rows)
    o = other.load()
    o[1]["Model"] = "other"
    other.save(o)
    rows[0]["Notes"] = "step2"                # long runner's in-memory b is stale
    long_runner.save(rows)
    got = {r["FileID"]: r for r in LibraryStore(store.path, COLS).load()}
    assert got["b"]["Model"] == "other"
    assert (got["a"]["Model"], got["a"]["Notes"]) == ("step1", "step2")


def test_crash_mid_write_leaves_old_file_intact(store, monkeypatch):
    s = seed(store, [row("a", Model="old")])
    before = open(store.path, encoding="utf-8").read()
    rows = s.load()
    rows[0]["Model"] = "new"

    def boom(*a, **k):
        raise OSError("disk full")
    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError):
        s.save(rows)
    assert open(store.path, encoding="utf-8").read() == before
    leftovers = [f for f in os.listdir(os.path.dirname(store.path)) if f.endswith(".tmp")]
    assert leftovers == []


def _write_one(path, fid, value):
    s = LibraryStore(path, COLS)
    for _ in range(5):                        # several saves each, to interleave
        rows = s.load()
        for r in rows:
            if r["FileID"] == fid:
                r["Model"] = value
                r["Notes"] += "."
        s.save(rows)


def test_concurrent_processes_all_persist(store):
    ids = ["p0", "p1", "p2", "p3"]
    seed(store, [row(i) for i in ids])
    ctx = multiprocessing.get_context("spawn")
    procs = [ctx.Process(target=_write_one, args=(store.path, i, f"v-{i}")) for i in ids]
    for p in procs:
        p.start()
    for p in procs:
        p.join(30)
        assert p.exitcode == 0
    got = {r["FileID"]: r for r in LibraryStore(store.path, COLS).load()}
    for i in ids:
        assert got[i]["Model"] == f"v-{i}"
        assert got[i]["Notes"] == "....."


def test_backup_copies_with_timestamp_first(store, tmp_path):
    seed(store, [row("a")])
    dest = store.backup(str(tmp_path / "bk"), "pre-thing")
    name = os.path.basename(dest)
    assert name.endswith("-pre-thing.json") and name[:4].isdigit()
    assert open(dest).read() == open(store.path).read()


# --------------------------------------------------------------------------- #
# process_library's wrappers
# --------------------------------------------------------------------------- #

def test_load_library_normalises_legacy_values(library):
    s = pl.LibraryStore(pl.LIBRARY_PATH, pl.COLUMNS)
    rows = s.load()
    rows[0].update(State="enriched", OutputPath="processed-files/cameras/x.pdf",
                   IssueDate="September-October 1975")
    s.save(rows)
    pl._STORE = None
    r = next(r for r in pl.load_library() if r["FileID"] == rows[0]["FileID"])
    assert (r["State"], r["OutputPath"], r["IssueDate"]) == ("new", "cameras/x.pdf", "1975-0910")


def test_save_library_reports_conflicts(library, capsys):
    rows = pl.load_library()
    other = pl.LibraryStore(pl.LIBRARY_PATH, pl.COLUMNS)
    o = other.load()
    o[0]["Products"] = "nikon/f3"
    other.save(o)
    rows[0]["Products"] = "nikon/f2"
    pl.save_library(rows)
    assert "also changed elsewhere" in capsys.readouterr().out
