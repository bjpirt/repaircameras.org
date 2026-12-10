"""
library_store.py — the library's on-disk store: one JSON file, safe to write
from several processes at once.

The library used to be an .xlsx. It moved to JSON for two reasons:

  * Diffs. The file is committed, and `git diff library.json` shows exactly which
    cells a run changed. A binary spreadsheet only ever said "file changed".
  * Concurrent writers. `scan` and `process` can run for hours, Claude agents
    write rows in parallel, and the browser app saves whenever you click. Each of
    them rewriting the whole file from its own in-memory copy would silently undo
    the others' work.

How concurrent writes stay safe — merge-on-save:

  1. `load()` reads the file and remembers what it read (the *baseline*).
  2. The caller changes rows in memory however it likes.
  3. `save(rows)` takes an exclusive lock, re-reads the file as it is *now*, and
     applies only the differences between the baseline and `rows` — per row and
     per field, plus rows added or removed. Everything else on disk (other
     writers' changes) is kept.
  4. The result is written to a temp file and renamed into place, so a crash
     can never leave a half-written library.

If both sides changed the same field, this process's value wins and the
conflict is reported, so nothing is lost silently.

Reads are cached in the process by the file's identity (inode, size, mtime,
ctime): every write replaces the file, so a changed file is always read again.
The library app reads it on every request, which is what this is for.

This module knows nothing about cameras or the pipeline: rows are plain dicts of
strings keyed by an id column, and the column list is passed in.
"""

import fcntl
import json
import os
import shutil
import tempfile
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass, field

Row = dict
RowsById = dict  # {row id: row}


@dataclass
class Conflict:
    """A field that changed both on disk and in memory since the last load."""
    row_id: str
    column: str
    disk_value: str
    our_value: str


@dataclass
class MergeResult:
    rows: list
    conflicts: list = field(default_factory=list)


# --------------------------------------------------------------------------- #
# The merge — a pure function, so it can be tested on its own
# --------------------------------------------------------------------------- #

def merge(baseline: RowsById, ours: RowsById, disk: RowsById) -> MergeResult:
    """Three-way merge of row sets, keyed by row id.

    baseline — what we loaded; ours — what we want to write; disk — what's there now.
    Only what *we* changed relative to the baseline is applied on top of disk."""
    result = {rid: dict(row) for rid, row in disk.items()}
    conflicts = []

    for rid, our_row in ours.items():
        base_row = baseline.get(rid)
        if base_row is None:
            # We added this row. If someone else added it too, ours wins.
            result[rid] = dict(our_row)
            continue
        if rid not in result:
            # Someone else deleted a row we only loaded: respect the deletion,
            # unless we changed it, in which case our edit brings it back.
            if our_row != base_row:
                result[rid] = dict(our_row)
            continue
        disk_row = result[rid]
        for col in set(our_row) | set(base_row):
            ours_v, base_v = our_row.get(col, ""), base_row.get(col, "")
            if ours_v == base_v:
                continue                      # we didn't touch it: keep disk's value
            disk_v = disk_row.get(col, "")
            if disk_v != base_v and disk_v != ours_v:
                conflicts.append(Conflict(rid, col, disk_v, ours_v))
            disk_row[col] = ours_v

    for rid in baseline.keys() - ours.keys():
        result.pop(rid, None)                 # we deleted it (e.g. scan pruned it)

    return MergeResult(rows=list(result.values()), conflicts=conflicts)


# --------------------------------------------------------------------------- #
# The store
# --------------------------------------------------------------------------- #

# {(path, columns): (file stamp, rows)}: the last read of each library file.
_READ_CACHE = {}
_READ_LOCK = threading.Lock()


class LibraryStore:
    """One JSON library file. `load()` then `save(rows)`; see the module docstring."""

    def __init__(self, path: str, columns: list, id_column: str = "FileID"):
        self.path = path
        self.columns = list(columns)
        self.id_column = id_column
        self.lock_path = path + ".lock"
        self._baseline: RowsById = {}

    # -- reading -------------------------------------------------------------- #

    def load(self) -> list:
        """All rows, as dicts with every column present and every value a string.
        Remembers them as the baseline the next `save()` merges against."""
        rows = self._read()
        self._baseline = self._by_id(rows)
        return [dict(r) for r in rows]

    def _read(self) -> list:
        """The file's rows, normalised. The list and its dicts may be shared with
        other readers (the read cache), so callers copy before changing them."""
        try:
            st = os.stat(self.path)
        except FileNotFoundError:
            return []
        key = (os.path.abspath(self.path), tuple(self.columns))
        stamp = (st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns)
        with _READ_LOCK:
            cached = _READ_CACHE.get(key)
        if cached and cached[0] == stamp:
            return cached[1]
        with open(self.path, encoding="utf-8") as f:
            rows = [self._normalise(r) for r in json.load(f)]
        with _READ_LOCK:
            _READ_CACHE[key] = (stamp, rows)
        return rows

    def _normalise(self, row: Row) -> Row:
        """Every column, in column order, as a string. Unknown keys are dropped."""
        out = {}
        for col in self.columns:
            v = row.get(col, "")
            out[col] = "" if v is None else str(v)
        return out

    def _by_id(self, rows) -> RowsById:
        by_id = {}
        for row in rows:
            rid = row.get(self.id_column, "")
            if not rid:
                raise ValueError(f"row without {self.id_column}: {row}")
            if rid in by_id:
                raise ValueError(f"duplicate {self.id_column}: {rid}")
            by_id[rid] = row
        return by_id

    # -- writing -------------------------------------------------------------- #

    def save(self, rows) -> MergeResult:
        """Merge our changes since `load()` into the file as it is now, and write.
        Afterwards the saved rows become the new baseline, so calling `save()`
        again later (as `process` does after every upload) only applies what
        changed in between."""
        ours = self._by_id([self._normalise(r) for r in rows])
        with self.lock():
            disk = self._by_id(self._read())
            result = merge(self._baseline, ours, disk)
            self._write(result.rows)
        self._baseline = {rid: dict(r) for rid, r in ours.items()}
        return result

    def _write(self, rows):
        """Deterministic output — sorted by id, columns in order, one field per
        line — so the same data always produces the same bytes, and a diff shows
        only real changes. Written to a temp file and renamed into place."""
        rows = sorted((self._normalise(r) for r in rows), key=lambda r: r[self.id_column])
        text = json.dumps(rows, indent=1, ensure_ascii=False) + "\n"
        directory = os.path.dirname(os.path.abspath(self.path))
        fd, tmp = tempfile.mkstemp(prefix=".library-", suffix=".tmp", dir=directory)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(text)
                f.flush()
                os.fsync(f.fileno())
            # mkstemp creates the file owner-only; give it the mode a normal
            # write would have (or keep the existing file's).
            os.chmod(tmp, self._file_mode())
            os.replace(tmp, self.path)
        except BaseException:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise

    def _file_mode(self) -> int:
        if os.path.exists(self.path):
            return os.stat(self.path).st_mode & 0o777
        umask = os.umask(0)
        os.umask(umask)
        return 0o666 & ~umask

    @contextmanager
    def lock(self):
        """Exclusive lock across processes, held only for read-merge-write."""
        with open(self.lock_path, "w") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(f, fcntl.LOCK_UN)

    # -- backups -------------------------------------------------------------- #

    def backup(self, backup_dir: str, what: str) -> str:
        """Timestamped copy into backup_dir, named for the change about to happen.
        Timestamp first so the folder sorts chronologically."""
        stamp = time.strftime("%Y-%m-%d-%H%M%S")
        ext = os.path.splitext(self.path)[1]
        dest = os.path.join(backup_dir, f"{stamp}-{what}{ext}")
        os.makedirs(backup_dir, exist_ok=True)
        shutil.copy2(self.path, dest)
        return dest
