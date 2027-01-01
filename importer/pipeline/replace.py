"""
`process --replace-poor`: replace published PDFs much coarser than their raw files.

Many documents went up as copies made before the importer, at about 100 dpi from
originals of 150 to 600. This finds them, compresses each one's raw file again with
today's settings, checks the result really is sharper, and replaces the PDF on the
Internet Archive under the same name, so no link changes.

It's a mode of its own: no scan, and no other row is touched. Each document is
finished before the next, and nothing of the published copy changes until IA has
accepted the new one:

    1. compress the raw file to replaced-files/new/<name>.pdf and tag it
    2. copy the published PDF to replaced-files/<name>.pdf, to go back to
    3. upload the new one over the item's PDF
    4. move it to OutputPath, record its size and date, and remake the cover

So a run that stops can just be run again: a copy already made is reused, and a
finished document is no longer coarse, so it isn't found again.

A raw file that isn't the scan that was published (other pages, or they look
different) is listed but left alone, unless --different-scan: it may be another
edition.
"""

import json
import os
import shutil
import time
from concurrent.futures import ThreadPoolExecutor

import clashes
import process_library as pl

from . import covers, quality, rename

# Published scans up to this resolution are looked at. 150 is readable; the old
# copies at about 100 aren't always.
POOR_DPI = 130
# How many times the pixels across a page the original, and the new copy, must have
WORTHWHILE = 1.25
WORKERS = 6


def folder() -> str:
    """Beside processed-files/, whose layout this must not disturb."""
    return os.path.join(os.path.dirname(pl.PROCESSED), "replaced-files")


def old_copy(row) -> str:
    return os.path.join(folder(), rename.wanted_file(row["ArchiveId"].strip()))


def new_copy(row) -> str:
    return os.path.join(folder(), "new", rename.wanted_file(row["ArchiveId"].strip()))


def raw_file(row) -> str:
    return os.path.join(pl.INCOMING, (row.get("RawPath") or "").strip())


# -- finding them --------------------------------------------------------------------

class Measurements:
    """quality.measure and quality.difference, remembered between runs by the files'
    sizes and times: measuring every published PDF takes a minute or two."""

    def __init__(self):
        self.path = os.path.join(folder(), "measurements.json")
        self.known = self._read()

    def _read(self) -> dict:
        try:
            with open(self.path, encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, ValueError):
            return {}

    @staticmethod
    def _key(*paths) -> str:
        stats = [(path, os.stat(path)) for path in paths]
        return " | ".join(f"{os.path.relpath(path, pl.INCOMING)} {s.st_size} {s.st_mtime_ns}"
                          for path, s in stats)

    def _remember(self, key, work):
        if key not in self.known:
            self.known[key] = work()
        return self.known[key]

    def measure(self, pdf) -> dict:
        return self._remember(self._key(pdf), lambda: quality.measure(pdf))

    def difference(self, pdf, raw, pages, raw_pages) -> str:
        return self._remember(self._key(pdf, raw),
                              lambda: quality.difference(pdf, raw, pages, raw_pages))

    def save(self):
        """Adds to whatever another run has saved meanwhile."""
        os.makedirs(folder(), exist_ok=True)
        self.known = {**self._read(), **self.known}
        part = f"{self.path}.{os.getpid()}.part"
        with open(part, "w", encoding="utf-8") as fh:
            json.dump(self.known, fh, indent=1)
        os.replace(part, self.path)


def _look(row, below, seen):
    """What's known of a row whose published copy is coarse and its original
    isn't: {"row", "published", "original", "different"}; else None. Or {"row",
    "error"} when a file can't be read."""
    staged, raw = pl.resolve_output_path(row), raw_file(row)
    if not (os.path.isfile(staged) and os.path.isfile(raw)):
        return None
    try:
        published = seen.measure(staged)
        if published["dpi"] is None or published["dpi"] > below:
            return None
        original = seen.measure(raw)
        if not quality.sharper(original, published, WORTHWHILE):
            return None
        return {"row": row, "published": published, "original": original,
                "different": seen.difference(staged, raw, published["pages"], original["pages"])}
    except (quality.Unreadable, OSError) as exc:
        return {"row": row, "error": str(exc)}


def find(ctx, below) -> list:
    """Every published row to consider, coarsest first."""
    rows = [r for r in ctx.select("processed") if (r.get("ArchiveId") or "").strip()]
    ctx.progress.stage("replace", "Looking for poor copies", len(rows))
    print(f"replace: measuring {len(rows)} published PDF(s)…", flush=True)
    seen = Measurements()
    with ThreadPoolExecutor(WORKERS) as pool:
        found = [f for f in pool.map(lambda r: _look(r, below, seen), rows) if f]
    seen.save()
    return sorted(found, key=lambda f: ("error" in f, f.get("published", {}).get("dpi", 0),
                                        f["row"]["ArchiveId"]))


def resolution(measured) -> str:
    return f"{measured['dpi']} dpi" if measured["dpi"] else "drawn"


# -- the run ---------------------------------------------------------------------------

def run(ctx) -> int:
    args = ctx.args
    below = args.below_dpi or POOR_DPI
    found = find(ctx, below)
    unreadable = [f for f in found if "error" in f]
    found = [f for f in found if "error" not in f]
    different = [] if args.different_scan else [f for f in found if f["different"]]
    todo = [f for f in found if f not in different]

    for f in unreadable:
        print(f"  can't read {f['row']['ArchiveId']}: {f['error']}")
    if different:
        print(f"\nreplace: leaving {len(different)} whose original isn't the scan that was "
              "published (look at each; --different-scan --only NAME replaces it anyway):")
        for f in different:
            print(f"  {_line(f)}\n      {f['different']}; original: {f['row']['RawPath']}")
    if not todo:
        print("\nreplace: nothing to replace.")
        return 0
    total = len(todo)
    if args.limit:
        todo = todo[:args.limit]
    print(f"\nreplace: {total} published at {below} dpi or less from a sharper original"
          + (f"; doing {len(todo)}" if len(todo) < total else "") + ":")
    for f in todo:
        print(f"  {_line(f)}")
    if ctx.dry_run:
        print("\n         DRY RUN — nothing compressed, uploaded or written.")
        return 0

    exe, why = pl.find_pdfcompress()
    if not exe:
        print(f"replace: {why}")
        return 1
    counts = {"replaced": 0, "prepared": 0, "not better": 0, "failed": 0}
    ctx.progress.stage("replace", "Replacing", len(todo))
    for n, f in enumerate(todo, 1):
        ctx.progress.item(n, rename.wanted_file(f["row"]["ArchiveId"]), "compressing")
        print(f"\n[{n}/{len(todo)}] {_line(f)}", flush=True)
        outcome = _replace(ctx, f, exe)
        if outcome == "stop":
            break
        counts[outcome] += 1
    print("\nreplace: " + ", ".join(f"{n} {what}" for what, n in counts.items() if n) + ".")
    if counts["replaced"]:
        print(f"         The old PDFs are in {folder()}.")
        print("         library.json and the covers are left uncommitted, for you to review.")
    return 1 if counts["failed"] else 0


def _line(f) -> str:
    row = f["row"]
    return (f"{row['ArchiveId'].removeprefix(pl.IA_ID_PREFIX)}  "
            f"{resolution(f['published'])} -> {resolution(f['original'])}, "
            f"{f['original']['pages']} pages")


def _replace(ctx, f, exe) -> str:
    """One document, start to finish. Returns what happened, or "stop" when IA
    won't take any more."""
    row = f["row"]
    identifier = row["ArchiveId"].strip()
    staged, new = pl.resolve_output_path(row), new_copy(row)
    if os.path.basename(staged) != os.path.basename(new):
        print(f"        FAILED: its PDF isn't named after its item ({os.path.basename(new)}): "
              "correct the row first")
        return "failed"
    shared = clashes.clashes(row, ctx.rows)
    if shared:
        print("        FAILED: " + "; ".join(shared))
        return "failed"

    try:
        _prepare(ctx, row, exe, new)
        made = quality.measure(new)
    except Exception as exc:                   # noqa: BLE001 — report, go on to the next
        print(f"        FAILED: {exc}")
        return "failed"
    if made["pages"] != f["original"]["pages"]:
        print(f"        FAILED: the new copy has {made['pages']} pages, the original "
              f"{f['original']['pages']}")
        os.remove(new)
        return "failed"
    if not quality.sharper(made, f["published"], WORTHWHILE):
        print(f"        not better once compressed ({resolution(made)}): left as it is")
        os.remove(new)
        return "not better"
    print(f"        {resolution(f['published'])}, {os.path.getsize(staged):,} bytes -> "
          f"{resolution(made)}, {os.path.getsize(new):,} bytes")
    if ctx.args.skip_upload:
        print(f"        ready to upload: {new}")
        return "prepared"

    old = old_copy(row)
    if not os.path.isfile(old):                # an earlier try may have kept it already
        shutil.copy2(staged, old + ".part")
        os.replace(old + ".part", old)

    ctx.progress.step("uploading")
    if not pl.wait_for_ia_capacity(identifier):
        print("        stopping: IA is still rate-limiting us.")
        return "stop"
    try:
        url = pl.upload_to_archive(new, identifier, pl.build_ia_metadata(row))
    except Exception as exc:                   # noqa: BLE001 — report and go on
        print(f"        UPLOAD FAILED: {exc}")
        if "appears to be spam" in str(exc).lower():
            print("        IA has flagged this account's upload rate as spam. Wait some hours, "
                  "then run it again with --limit.")
            return "stop"
        return "failed"
    shutil.move(new, staged)
    row["ArchiveUploaded"] = ctx.today
    row["ArchiveSize"] = str(os.path.getsize(staged))
    row["ArchiveVerified"] = ""                # the check stage fills it once IA lists it
    ctx.save()
    print(f"        replaced: {url}")
    try:
        covers.make_cover(staged, covers.cover_path(ctx.repo_root, row))
    except Exception as exc:                   # noqa: BLE001 — the old cover stays
        print(f"        couldn't remake its cover: {exc}")
    return "replaced"


def _prepare(ctx, row, exe, new):
    """The raw file, compressed and tagged, at `new`. One a run stopped before
    uploading left there is used again if the raw file hasn't changed since."""
    raw = raw_file(row)
    if os.path.isfile(new) and os.path.getmtime(new) >= os.path.getmtime(raw):
        print("        using the copy already compressed")
    else:
        started = time.time()
        pl.compress_to(exe, raw, new, pl.compress_options(ctx.args), verbose=ctx.args.verbose)
        print(f"        compressed in {time.time() - started:.0f}s")
    pl.tag_pdf(new, new, row)
