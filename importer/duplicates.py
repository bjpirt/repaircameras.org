"""
Suspected duplicates by metadata: same make, same model, similar page count.

This is the quick, cheap test that the pixel-based checks can't do. The
fingerprint pass in `scan` and find_duplicates.py both match the same
*digitisation*; two independent scans of one manual are unmatchable by pixels
(measured — see CLAUDE.md). But they still share a make, a model and, give or
take a cover or a blank, a page count. So that is the test here.

The second source is find_duplicates.py, when its results have been saved
(PAGE_RESULTS_PATH). It matches the same *scan* page by page, so it catches
what metadata can't: a compilation that contains published files, or a twin
whose make or model was recorded differently. Those come first in the list.

It only ever *suggests*. The result goes in the `DuplicateOf` column as the
FileIDs of the likely twins; deciding is done by hand in the library app's
compare page, which sets State = duplicate or dismisses the pair.

How sure a suggestion is (`confidence`) is worked out when asked, from the same
evidence, never stored — so a fresh find_duplicates.py run re-rates every pair:

  certain   same scan: equal page counts, >= 95% of pages matched in order
  probable  same scan for most of it: >= 90% of the smaller file matched
            (one file containing the other, or a few unmatched pages)
  possible  anything less: a partial page overlap, or only make + model +
            page count (and perhaps scan's one-page fingerprint)

Only `certain` pairs are ever settled without you (`scan --settle-duplicates`,
`settle()`): the copy on the Archive, else the most-reviewed, else the longest
and largest file is kept; the rest become `duplicate`, noted as on the compare
page. Probable and possible pairs are left for the compare page.

Rules:
  * Only rows the pipeline still owns (new / guessed) get a DuplicateOf value,
    recomputed from scratch every time, so it never goes stale. A row set aside
    (error / duplicate / multifile) has it cleared — it's out of the running, and
    leaving the value would keep it on the duplicates list. A ready or processed
    row keeps whatever it had, frozen like everything else in it.
  * The rows they can point at are any row except one already set aside
    (error / duplicate / multifile) — in particular a processed one, since "we
    already published this" is the most useful thing to learn.
  * A pair dismissed as "not duplicates" is recorded in Notes as a
    `not-dup: <FileID>, …` segment on either row, and never suggested again.
"""

import json
import os
import re
import threading

import process_library as pl

# Two page counts are "similar" if they differ by at most this fraction of the
# larger, or by MIN_PAGE_SLACK pages, whichever is more. Measured on the first
# 50 guessed rows: separate scans of one manual differ by 0–9% (OM-1 177/168,
# GX680 367/390 is the outlier at 6%), while different documents for the same
# body differ by more (Leica IIIf 140/123 = 12%, Konica Auto S3 74/85 = 13%).
PAGE_TOLERANCE = 0.10
MIN_PAGE_SLACK = 2

# find_duplicates.py's results, saved with
#   uv run python find_duplicates.py raw-files --json page-duplicates.json
# and read, when present, as a second source of suggestions.
PAGE_RESULTS_PATH = os.path.join(pl.MANUALS_ROOT, "page-duplicates.json")
# A page-level "overlap" counts only when it covers this share of the smaller file.
MIN_OVERLAP_SHARE = 0.5

# How sure a pair is. A page-matched share is matched pages / the smaller file's
# pages. Only actually-matched pages count, so a rotated or blank page lowers it
# (rotation is deliberately not matched): the levels err towards asking you.
CERTAIN_SHARE = 0.95
PROBABLE_SHARE = 0.90
LEVELS = ("certain", "probable", "possible")

# Which rows settle() may set aside — never one you've reviewed (ready), parked
# (later) or that is on the Archive.
SETTLEABLE_STATES = ("new", "guessed")
KEPT_NOTE = "duplicate of"

SET_ASIDE_STATES = ("error", "out-of-scope", "duplicate", "multifile")
COLUMN = "DuplicateOf"
NOT_DUP = "not-dup:"
SEPARATOR = ", "


def model_key(row: dict):
    """(make, model) of the row's headline product, normalised so 'OM-10' matches
    'OM10', or None until its product is identified."""
    make, model, _type = pl.row_product(row)
    make, model = _norm(make), _norm(model)
    return (make, model) if make and model else None


def _norm(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (value or "").lower())


def pages(row: dict):
    try:
        return int(row.get("Pages") or "")
    except ValueError:
        return None


def similar_pages(a: int, b: int) -> bool:
    return abs(a - b) <= max(MIN_PAGE_SLACK, PAGE_TOLERANCE * max(a, b))


# --------------------------------------------------------------------------- #
# The column and the Notes segment, as lists of FileIDs
# --------------------------------------------------------------------------- #

def ids_in(value: str) -> list:
    return [s for s in (part.strip() for part in (value or "").split(",")) if s]


def suspected(row: dict) -> list:
    """The FileIDs in a row's DuplicateOf."""
    return ids_in(row.get(COLUMN, ""))


def dismissed(row: dict) -> set:
    """FileIDs this row has been declared *not* a duplicate of."""
    out = set()
    for segment in (row.get("Notes") or "").split(" | "):
        segment = segment.strip()
        if segment.startswith(NOT_DUP):
            out.update(ids_in(segment[len(NOT_DUP):]))
    return out


def dismiss(row: dict, other_id: str):
    """Record on `row` that it is not a duplicate of `other_id`."""
    ids = sorted(dismissed(row) | {other_id})
    kept = [s for s in (row.get("Notes") or "").split(" | ")
            if s.strip() and not s.strip().startswith(NOT_DUP)]
    row["Notes"] = " | ".join(kept + [NOT_DUP + " " + SEPARATOR.join(ids)])


# --------------------------------------------------------------------------- #
# Page-level matches, from find_duplicates.py
# --------------------------------------------------------------------------- #

def load_page_matches(rows, path=None) -> dict:
    """find_duplicates.py's saved results, keyed by FileID on both sides:
    {FileID: {other FileID: relation}}, or {} when there are none.

    Each relation is from the key row's side: verdict, matched (pages),
    pages / other_pages, and runs [{from, to, other_from, other_to}] (1-based).
    Results are by path, so a file that has moved since simply doesn't match."""
    relationships = _page_results(path or PAGE_RESULTS_PATH)
    by_path = {r.get("RawPath"): r["FileID"] for r in rows if r.get("RawPath")}

    matches = {}
    for rel_a, rel_b, rel in relationships:
        a, b = by_path.get(rel_a), by_path.get(rel_b)
        if not a or not b or a == b or not _counts(rel):
            continue
        runs = rel.get("runs", [])
        matches.setdefault(a, {})[b] = _relation(rel, rel["pages_a"], rel["pages_b"], [
            {"from": r["a_from"], "to": r["a_to"],
             "other_from": r["b_from"], "other_to": r["b_to"]} for r in runs])
        matches.setdefault(b, {})[a] = _relation(rel, rel["pages_b"], rel["pages_a"], [
            {"from": r["b_from"], "to": r["b_to"],
             "other_from": r["a_from"], "other_to": r["a_to"]} for r in runs])
    return matches


# {(results path, raw-files root): (file stamp, relationships)}: the last read.
_PAGE_RESULTS = {}
_PAGE_RESULTS_LOCK = threading.Lock()


def _page_results(path) -> list:
    """The saved relationships as [(a, b, relationship)], a and b relative to
    raw-files/ the way RawPath is. Read again only when the file changes (the
    library app asks on every request)."""
    try:
        st = os.stat(path)
    except FileNotFoundError:
        return []
    root = os.path.realpath(pl.INCOMING)
    key, stamp = (os.path.abspath(path), root), (st.st_ino, st.st_size, st.st_mtime_ns)
    with _PAGE_RESULTS_LOCK:
        cached = _PAGE_RESULTS.get(key)
    if cached and cached[0] == stamp:
        return cached[1]
    with open(path, encoding="utf-8") as f:
        relationships = json.load(f).get("relationships", [])
    folders = {}                    # each folder resolved once, not each file

    def relative(p):
        folder, name = os.path.split(p)
        if folder not in folders:
            folders[folder] = os.path.realpath(folder)
        return os.path.relpath(os.path.join(folders[folder], name), root)

    out = [(relative(rel["a"]), relative(rel["b"]), rel) for rel in relationships]
    with _PAGE_RESULTS_LOCK:
        _PAGE_RESULTS[key] = (stamp, out)
    return out


def _counts(rel: dict) -> bool:
    """Identical and contained always; an overlap only if it's most of the smaller
    document — a few shared pages (one exploded diagram) isn't a duplicate."""
    if rel["verdict"] in ("identical", "contains"):
        return True
    smaller = min(rel["pages_a"], rel["pages_b"]) or 1
    return rel["matched_pages"] / smaller >= MIN_OVERLAP_SHARE


def _relation(rel, own_pages, other_pages, runs) -> dict:
    return {"verdict": rel["verdict"], "matched": rel["matched_pages"],
            "pages": own_pages, "other_pages": other_pages, "runs": runs}


# --------------------------------------------------------------------------- #
# Finding them
# --------------------------------------------------------------------------- #

def candidates(row: dict, rows, page_matches=None) -> list:
    """FileIDs of the rows `row` probably duplicates: page-level matches first
    (most pages in common first), then make + model (closest page count first)."""
    return _candidates(row, _Lookup(rows, page_matches or {}))


def refresh(rows, page_matches=None) -> int:
    """Recompute DuplicateOf on every new/guessed row, and clear it on rows set
    aside. Page-level matches are read from PAGE_RESULTS_PATH unless given.
    Returns how many rows changed."""
    if page_matches is None:
        page_matches = load_page_matches(rows)
    lookup = _Lookup(rows, page_matches)
    changed = 0
    for row in rows:
        if row.get("State") in pl.DERIVED_STATES:
            value = SEPARATOR.join(_candidates(row, lookup))
        elif row.get("State") in SET_ASIDE_STATES:
            value = ""
        else:
            continue
        if row.get(COLUMN, "") != value:
            row[COLUMN] = value
            changed += 1
    return changed


class _Lookup:
    """The library indexed the two ways candidates are found."""

    def __init__(self, rows, page_matches):
        self.by_id = {r["FileID"]: r for r in rows}
        self.by_model = {}
        for row in rows:
            key = model_key(row)
            if key and pages(row) is not None and row.get("State") not in SET_ASIDE_STATES:
                self.by_model.setdefault(key, []).append(row)
        self.page_matches = page_matches


def _candidates(row: dict, lookup: _Lookup) -> list:
    mine = dismissed(row)

    def allowed(other):
        return (other is not None and other["FileID"] != row["FileID"]
                and other.get("State") not in SET_ASIDE_STATES
                and other["FileID"] not in mine and row["FileID"] not in dismissed(other))

    by_pages = sorted(lookup.page_matches.get(row["FileID"], {}).items(),
                      key=lambda item: (-item[1]["matched"], item[0]))
    found = [oid for oid, _ in by_pages if allowed(lookup.by_id.get(oid))]

    key, own = model_key(row), pages(row)
    if key is not None and own is not None:
        similar = sorted((o for o in lookup.by_model.get(key, [])
                          if allowed(o) and similar_pages(own, pages(o))),
                         key=lambda o: (abs(pages(o) - own), o["FileID"]))
        found += [o["FileID"] for o in similar if o["FileID"] not in found]
    return found


# --------------------------------------------------------------------------- #
# How sure: certain / probable / possible
# --------------------------------------------------------------------------- #

def confidence(row: dict, other: dict, page_matches: dict) -> dict:
    """{"level", "reason"} for the suggestion that `row` duplicates `other`."""
    rel = page_matches.get(row["FileID"], {}).get(other["FileID"])
    if rel:
        smaller = min(rel["pages"], rel["other_pages"]) or 1
        share = rel["matched"] / smaller
        if (rel["verdict"] == "identical" and rel["pages"] == rel["other_pages"]
                and share >= CERTAIN_SHARE):
            return {"level": "certain",
                    "reason": f"same scan: {rel['matched']} of {rel['pages']} pages match in order"}
        if share >= PROBABLE_SHARE:
            if rel["pages"] == rel["other_pages"]:
                what = f"{rel['matched']} of {rel['pages']} pages match"
            else:
                what = (f"{rel['matched']} of the {smaller}-page file's pages are in the "
                        f"{max(rel['pages'], rel['other_pages'])}-page one")
            return {"level": "probable", "reason": f"same scan for most of it: {what}"}
        return {"level": "possible",
                "reason": f"shares {rel['matched']} of {smaller} pages (a partial overlap)"}
    reason = "same make and model, similar page count; no page-by-page evidence"
    if _fingerprint_note(row, other):
        reason += " (the middle page matches)"
    return {"level": "possible", "reason": reason}


def _fingerprint_note(row: dict, other: dict) -> bool:
    """scan's one-page fingerprint flagged this pair (`content-dup of <FileID>`)."""
    def names(a, b):
        return any(s.strip() == f"content-dup of {b['FileID']}"
                   for s in (a.get("Notes") or "").split(" | "))
    return names(row, other) or names(other, row)


def levels(row: dict, rows, page_matches=None) -> dict:
    """{FileID: {"level", "reason"}} for each suspect in the row's DuplicateOf."""
    if page_matches is None:
        page_matches = load_page_matches(rows)
    by_id = {r["FileID"]: r for r in rows}
    return {oid: confidence(row, by_id[oid], page_matches)
            for oid in suspected(row) if oid in by_id}


def all_levels(rows, page_matches=None) -> dict:
    """levels() for every row that has suspects, reading the page results once."""
    if page_matches is None:
        page_matches = load_page_matches(rows)
    by_id = {r["FileID"]: r for r in rows}
    out = {}
    for row in rows:
        ids = [oid for oid in suspected(row) if oid in by_id]
        if ids:
            out[row["FileID"]] = {oid: confidence(row, by_id[oid], page_matches)
                                  for oid in ids}
    return out


# --------------------------------------------------------------------------- #
# Settling the certain ones
# --------------------------------------------------------------------------- #

def mark_duplicate(row: dict, kept_id: str):
    """Set `row` aside as a duplicate of `kept_id`, with the note saying which copy
    was kept (replacing an earlier one). The compare page does the same."""
    row["State"] = "duplicate"
    segments = [s for s in (row.get("Notes") or "").split(" | ")
                if s.strip() and not s.strip().startswith(KEPT_NOTE)]
    row["Notes"] = " | ".join(segments + [f"{KEPT_NOTE} {kept_id}"])


def _in_folder(row: dict, folder: str) -> bool:
    """Is the row's file under `folder` (a path relative to raw-files/)?"""
    folder = folder.strip("/")
    return (row.get("RawPath") or "").startswith(folder + "/")


def _keep_rank(row: dict, prefer=()):
    """Lower sorts first = the copy to keep: on the Archive, then reviewed (ready);
    then a file in a `prefer` folder (earlier folders first); then guessed, then
    new; then more pages, a larger file, and the FileID."""
    state = row.get("State")
    order = 0 if state in pl.ON_ARCHIVE_STATES else 1 if state == "ready" else 2
    folder = next((i for i, f in enumerate(prefer) if _in_folder(row, f)), len(prefer))
    reviewed = 0 if state == "guessed" else 1
    try:
        size = os.path.getsize(os.path.join(pl.INCOMING, row.get("RawPath", "")))
    except OSError:
        size = 0
    return (order, folder, reviewed, -(pages(row) or 0), -size, row["FileID"])


def settle(rows, page_matches=None, prefer=()) -> list:
    """Set aside every new/guessed row that is a *certain* duplicate, in place.

    Certain pairs are joined into groups (same scan is transitive); each group
    keeps one row (_keep_rank; `prefer` lists raw-files/ folders whose copies win
    over other unreviewed ones) and every settleable row in it becomes `duplicate`
    of that one. Rows on the Archive, ready or later are never set aside, and a
    dismissed pair never joins. Returns [(dropped row, kept row, reason)]."""
    if page_matches is None:
        page_matches = load_page_matches(rows)
    refresh(rows, page_matches)                # suspects as of now
    by_id = {r["FileID"]: r for r in rows}
    parent = {}

    def find(x):
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    reasons = {}
    for row in rows:
        if row.get("State") not in SETTLEABLE_STATES:
            continue
        for oid, rating in levels(row, rows, page_matches).items():
            if rating["level"] == "certain":
                parent[find(row["FileID"])] = find(oid)
                reasons.setdefault(row["FileID"], rating["reason"])
                reasons.setdefault(oid, rating["reason"])

    groups = {}
    for fid in list(parent):
        groups.setdefault(find(fid), []).append(by_id[fid])

    settled = []
    for members in groups.values():
        rank = lambda r: _keep_rank(r, prefer)
        keep = min(members, key=rank)
        for row in sorted(members, key=rank):
            if row is keep or row.get("State") not in SETTLEABLE_STATES:
                continue
            mark_duplicate(row, keep["FileID"])
            settled.append((row, keep, reasons.get(row["FileID"], "")))
    if settled:
        refresh(rows, page_matches)            # their suggestions are spent
    return settled
