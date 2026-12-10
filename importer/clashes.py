"""
Two rows must never share a staged file or an Internet Archive item.

Both come from the filename: the staged copy is processed-files/<OutputPath>, and
the IA identifier is repaircameras-<stem> (build_archive_id). When two rows
share either, `process` would upload one row's PDF under the other's metadata,
replace a published item's file, put two documents on one site page, or (--adopt)
claim someone else's item. So:

  * `process` holds back a row that clashes (upload, adopt) and says why;
  * the app won't let a row become `ready` while it clashes.

Only rows that have a claim count against a row: `ready` (about to go up) and
those on IA. Guessed/later rows may share a name for now — whichever is
confirmed second is stopped, and NewFilename fixes it.
"""

from functools import lru_cache

import process_library as pl

CLAIMING_STATES = ("ready",) + pl.HAS_ARCHIVE_ITEM_STATES
SET_ASIDE_STATES = ("error", "out-of-scope", "duplicate", "multifile")


def identifier(row: dict) -> str:
    """The IA item the row has, or would get on upload."""
    return _identifier(row.get("ArchiveId") or "", row.get("PublishedPath") or "",
                       row.get("OutputPath") or "")


# Remembered: the app checks every row's on each preview, and building one
# (folding accents) is most of the check's time.
@lru_cache(maxsize=32768)
def _identifier(archive_id: str, published_path: str, output_path: str) -> str:
    return archive_id.strip() or pl.build_archive_id(
        {"PublishedPath": published_path, "OutputPath": output_path})


def output_key(row: dict) -> str:
    return (row.get("OutputPath") or "").strip().lower()


def clashes(row: dict, rows, among=CLAIMING_STATES) -> list:
    """Why `row` can't safely go up: one line per other row, in a state listed
    in `among` (None = any row not set aside), with the same OutputPath or IA
    identifier. Empty when it's clear."""
    mine_path, mine_id = output_key(row), identifier(row)
    reasons = []
    for other in rows:
        if other.get("FileID") == row.get("FileID"):
            continue
        state = other.get("State")
        if (state in SET_ASIDE_STATES) if among is None else (state not in among):
            continue
        whose = f"{other['FileID']} ({state})"
        if mine_path and output_key(other) == mine_path:
            reasons.append(f"OutputPath {row.get('OutputPath')} is also {whose}'s")
        elif mine_id and identifier(other) == mine_id:
            reasons.append(f"IA identifier {mine_id} is also {whose}'s")
    return reasons
