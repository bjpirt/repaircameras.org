"""
Page-1 thumbnails for the edit page's "Published for this camera" strip.

Rendered with poppler's pdftoppm from the record's raw PDF, or from its staged
copy under processed-files/ when the raw has gone (a published row can outlive
its raw file), and cached as THUMB_DIR/<FileID>.png — gitignored, safe to
delete. A record's page 1 doesn't change under the same FileID (it's a hash of
the file), so a cached thumbnail never goes stale.
"""

import os
import subprocess
import tempfile

import process_library as pl

THUMB_DIR = os.path.join(pl.MANUALS_ROOT, "thumbnail-cache")
WIDTH = 240          # pixels; the strip shows them at about half that, for sharpness


class NoThumbnail(Exception):
    """No PDF to render, or it wouldn't render."""


def source_pdf(row: dict) -> str:
    """The raw PDF, else the staged one; each must stay inside its own folder."""
    for root, rel in ((pl.INCOMING, row.get("RawPath", "")),
                      (pl.PROCESSED, row.get("OutputPath", ""))):
        if not rel:
            continue
        root = os.path.realpath(root)
        path = os.path.realpath(os.path.join(root, rel))
        if path.startswith(root + os.sep) and os.path.isfile(path):
            return path
    raise NoThumbnail(f"no PDF for {row['FileID']}")


def thumbnail(row: dict) -> str:
    """Path of the record's page-1 PNG, rendering it the first time."""
    out = os.path.join(THUMB_DIR, f"{row['FileID']}.png")
    if os.path.isfile(out):
        return out
    src = source_pdf(row)
    os.makedirs(THUMB_DIR, exist_ok=True)
    # Render beside the cache and rename, so a request that dies half-way (or two
    # at once) never leaves a truncated PNG behind.
    with tempfile.TemporaryDirectory(dir=THUMB_DIR) as tmp:
        stem = os.path.join(tmp, "page")
        try:
            subprocess.run(["pdftoppm", "-f", "1", "-l", "1", "-singlefile", "-png",
                            "-scale-to", str(WIDTH), src, stem],
                           check=True, capture_output=True, timeout=60)
        except (OSError, subprocess.SubprocessError) as e:
            raise NoThumbnail(f"couldn't render {row['FileID']}: {e}")
        os.replace(stem + ".png", out)
    return out
