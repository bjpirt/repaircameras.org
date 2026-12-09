"""
The rules for settling a suspected duplicate pair, from the compare page.

Suggestions come from duplicates.py (the DuplicateOf column). Three decisions:

  keep-a / keep-b   the other record becomes State = duplicate, with a
                    `duplicate of <FileID>` note saying which copy was kept.
  distinct          both records get a `not-dup:` note naming the other, so the
                    pair is never suggested again.

A record on the Internet Archive (uploaded, archived, processed, or corrected)
is never set aside — the same rule as the edit page: keeping a new scan *instead of* an archived one would mean replacing the file on IA and
the site, which this app doesn't do. Read-only records take no note either. For `distinct`, the note goes on whichever
records can take it — one is enough, since duplicates.py reads both sides.
"""

import duplicates
import process_library as pl

from . import records

DECISIONS = ("keep-a", "keep-b", "distinct")


def on_archive(row: dict) -> bool:
    return row.get("State") in pl.ON_ARCHIVE_STATES


def side(row: dict) -> dict:
    """What the compare page shows for one record."""
    return {**records.record_view(row), "can_set_aside": not on_archive(row)}


def view(rows, a_id: str, b_id: str) -> dict:
    """Both records, plus how their pages match (from find_duplicates.py) when known:
    `pages` is from a's side, so a run's `from` is a page of a, `other_from` of b."""
    if a_id == b_id:
        raise records.EditError("compare a record with a different one")
    a, b = records.find(rows, a_id), records.find(rows, b_id)
    page_matches = duplicates.load_page_matches(rows)
    return {"a": side(a), "b": side(b),
            "pages": page_matches.get(a["FileID"], {}).get(b["FileID"]),
            # How sure the suggestion is, with the one-line reason.
            "confidence": duplicates.confidence(a, b, page_matches)}


def decide(rows, a_id: str, b_id: str, decision: str):
    """Apply a decision to `rows` in place."""
    if decision not in DECISIONS:
        raise records.EditError(f"unknown decision {decision!r}")
    a, b = records.find(rows, a_id), records.find(rows, b_id)
    if a is b:
        raise records.EditError("compare a record with a different one")

    if decision == "distinct":
        editable = [r for r in (a, b) if r.get("State") not in records.READ_ONLY_STATES]
        if not editable:
            raise records.EditError("both records are on the Internet Archive (read-only)",
                                    status=409)
        for row, other in ((a, b), (b, a)):
            if row in editable:
                duplicates.dismiss(row, other["FileID"])
    else:
        keep, drop = (a, b) if decision == "keep-a" else (b, a)
        if on_archive(drop):
            raise records.EditError(
                f"{drop['FileID']} is on the Internet Archive: replacing it isn't "
                "supported here, so keep it and set the other aside", status=409)
        duplicates.mark_duplicate(drop, keep["FileID"])

    duplicates.refresh(rows)


def save_decision(a_id: str, b_id: str, decision: str) -> dict:
    """Load, decide, save (merging with concurrent writers)."""
    store, rows = records.open_library()
    decide(rows, a_id, b_id, decision)
    store.save(rows)
    return view(rows, a_id, b_id)
