"""
Covers: a picture of each published document's first page, for its file page and
the site's lists, at site/_data/covers/<stem>.jpg beside the thumbnails IA makes.

The stage makes one for every published row that hasn't one, from its staged copy,
so documents linked in this run get theirs and any missed before are caught up. To
make one again, delete it and run the stage. It never writes library.json.

`process --covers` runs this stage alone. With `--pdfs DIR` it reads the PDFs from
another checkout's processed-files/ (they aren't in git), without changing them.
"""

import os
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed

import process_library as pl

from . import repo

COVERS_SUBDIR = os.path.join("site", "_data", "covers")
# Shown at up to about 360 pixels, so still sharp on most high-resolution screens.
# Covers stay in git's history for good, so both numbers are kept modest.
WIDTH = 600
QUALITY = 65
# Rendered larger and shrunk: a black and white scan drawn straight at WIDTH is ragged.
RENDER_WIDTH = 2 * WIDTH
WORKERS = 4
TIMEOUT = 120       # seconds for one page: a few huge scans are slow, none this slow


def cover_path(repo_root: str, row: dict) -> str:
    return os.path.join(repo_root, COVERS_SUBDIR, f"{repo.document_id(row)}.jpg")


def make_cover(pdf: str, out: str):
    """Render `pdf`'s first page to `out`. Written whole or not at all, so a stop
    never leaves half a picture that looks done."""
    from PIL import Image

    with tempfile.TemporaryDirectory() as tmp:
        page = os.path.join(tmp, "page")
        done = subprocess.run(
            ["pdftoppm", "-f", "1", "-l", "1", "-singlefile", "-png",
             "-scale-to-x", str(RENDER_WIDTH), "-scale-to-y", "-1", pdf, page],
            capture_output=True, text=True, timeout=TIMEOUT)
        if not os.path.isfile(page + ".png"):
            raise RuntimeError((done.stderr or "").strip().split("\n")[-1]
                               or "pdftoppm made no picture")
        with Image.open(page + ".png") as image:
            height = max(1, round(image.height * WIDTH / image.width))
            small = image.convert("RGB").resize((WIDTH, height), Image.LANCZOS)
        part = f"{out}.part"
        small.save(part, "JPEG", quality=QUALITY, optimize=True, progressive=True)
        os.replace(part, out)


def staged_pdf(row: dict, pdfs: str = None) -> str:
    if not pdfs:
        return pl.resolve_output_path(row)
    rel = pl.strip_output_root(row.get("OutputPath"))
    return os.path.join(pdfs, rel) if rel else ""


def run(ctx) -> int:
    """Make the missing covers. Returns how many couldn't be made."""
    pdfs = getattr(ctx.args, "pdfs", None)
    published = [r for r in ctx.select("processed", "corrected")
                 if (r.get("ArchiveId") or "").strip()]
    todo = [r for r in published if not os.path.isfile(cover_path(ctx.repo_root, r))]
    ready = [r for r in todo if os.path.isfile(staged_pdf(r, pdfs))]
    absent = len(todo) - len(ready)
    if not todo:
        print("covers: every published document has one.")
        return 0
    if ctx.dry_run:
        print(f"covers: would make {len(ready)}"
              + (f"; {absent} have no staged copy to make one from" if absent else ""))
        return 0

    os.makedirs(os.path.join(ctx.repo_root, COVERS_SUBDIR), exist_ok=True)
    ctx.progress.stage("covers", "Making covers", len(ready))
    made = failed = 0
    with ThreadPoolExecutor(WORKERS) as pool:
        jobs = {pool.submit(make_cover, staged_pdf(r, pdfs), cover_path(ctx.repo_root, r)): r
                for r in ready}
        try:
            for n, job in enumerate(as_completed(jobs), 1):
                stem = repo.document_id(jobs[job])
                ctx.progress.item(n, stem)
                try:
                    job.result()
                    made += 1
                except Exception as exc:     # noqa: BLE001 — report and continue
                    print(f"  FAILED {stem}: {exc}")
                    failed += 1
        except BaseException:                # a stop: don't work through the rest first
            pool.shutdown(wait=False, cancel_futures=True)
            raise
    print(f"covers: made {made}, {failed} failed"
          + (f", {absent} have no staged copy to make one from" if absent else "") + ".")
    if made:
        print(f"        {COVERS_SUBDIR}/ is left uncommitted, for you to review and commit.")
    return failed + absent
