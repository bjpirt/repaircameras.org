"""
The rules for viewing and editing library records from the browser.

Plain functions over row dicts, separate from the HTTP layer (server.py), so
they can be tested directly. The pipeline's own rules are reused rather than
restated: vocabularies and derivation come from process_library, storage from
library_store.

Editing rules:
  * Only EDITABLE columns can be changed; anything else in a request is ignored.
  * Derived columns (Title, Description, …) are recomputed only for rows the
    pipeline still owns (new / guessed) — the same rule scan follows. A `ready`
    row keeps its derived columns, which for the published rows are hand-written.
    The exception is the overrides (TitleOverride, AuthorOverride,
    DescriptionOverride): typing one is an explicit say-so, so on a frozen row
    it's copied straight into its column. Clearing one there leaves the column
    as it is — nothing re-derives a frozen row.
  * Rows on the Internet Archive (uploaded / archived / processed) are read-only:
    their metadata is on IA, and once processed on the site too. Only `process`
    moves a row into or between those states. To correct one, the page unlocks
    the form (Reopen — nothing is saved yet) and saves with the "correct"
    action, which applies the edits and sets State to `corrected` in one go. The
    next `process` sends the changes and returns it (pipeline/archive.py). Until
    then a corrected row can be edited again but stays `corrected` — setting it
    aside would strand an IA item.
  * Values outside a vocabulary are allowed with a warning (a new make is
    legitimate); an unknown State is refused.
  * Products (the site's product ids, headline first) is worked out from the
    make, model and cameras covered against the repo's records
    (pipeline/site_records.py) when a row is confirmed or corrected with it
    blank; typing it overrides that. A headline with no record yet gets a new
    id, and `process` writes its record when the row goes live.
"""

import os

import clashes
import course_lessons
import duplicates
import process_library as pl
from pipeline import config, site_records
from pipeline.archive import settled_state
from pipeline.rename import wanted_file
from library_store import LibraryStore

EDITABLE = ["ProductType", "DocType", "Series", "Source", "Manufacturer", "Model", "IssueDate",
            "Lesson", "LessonPart", "LessonTitle", "CamerasCovered",
            "TitleOverride", "AuthorOverride", "DescriptionOverride", "NewFilename",
            "Products", "Notes", "State"]
DERIVED = [col for col, _ in pl.DERIVERS]
# On IA and not being corrected: only process changes these.
READ_ONLY_STATES = tuple(s for s in pl.ON_ARCHIVE_STATES if s != pl.CORRECTED) + (pl.WITHDRAWN,)
# Each save button: the State it sets (None keeps whatever the form says).
# "correct" is the one action allowed on a read-only row: the edits plus
# State = corrected.
ACTIONS = {"save": None, "confirm": "ready", "later": "later", "error": "error",
           "out-of-scope": "out-of-scope", "duplicate": "duplicate",
           "multifile": "multifile", "correct": pl.CORRECTED,
           # A processed row replaced by a better copy: kept on IA, off the site.
           # Only Notes (the reason) is taken from the form. Restore undoes it.
           "withdraw": pl.WITHDRAWN, "restore": None}
# Columns the table page needs; the full row is fetched per record.
TABLE_COLUMNS = ["FileID", "RawPath", "State", "ProductType", "DocType", "Source",
                 "Manufacturer", "Model", "Title", "ArchiveId", "Pages", "DuplicateOf",
                 "Notes"]


class EditError(Exception):
    """A request that can't be applied. `status` is the HTTP status to answer with."""

    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


# --------------------------------------------------------------------------- #
# Loading and saving — a fresh store per request, so concurrent requests (and
# other processes) merge rather than share one baseline
# --------------------------------------------------------------------------- #

def open_library():
    store = LibraryStore(pl.LIBRARY_PATH, pl.COLUMNS)
    rows = store.load()
    for row in rows:
        pl.normalise_legacy_values(row)
    return store, rows


def find(rows, file_id: str) -> dict:
    row = next((r for r in rows if r["FileID"] == file_id), None)
    if row is None:
        raise EditError(f"no record {file_id}", status=404)
    return row


# --------------------------------------------------------------------------- #
# Reading
# --------------------------------------------------------------------------- #

def table_rows(rows) -> list:
    """The table's columns, plus DuplicateLevels: {suspect FileID: certain /
    probable / possible} for each FileID in DuplicateOf."""
    rated = duplicates.all_levels(rows)
    return [{**{c: r.get(c, "") for c in TABLE_COLUMNS},
             "DuplicateLevels": {oid: v["level"]
                                 for oid, v in rated.get(r["FileID"], {}).items()}}
            for r in rows]


def record_view(row: dict, rows=None) -> dict:
    """The full row plus what the edit page needs to know about it. With `rows`,
    also a short summary of each suspected duplicate (from DuplicateOf)."""
    view = {
        "row": row,
        "read_only": row.get("State") in READ_ONLY_STATES,
        # A correction reopens a row on IA; a withdrawn one is restored first.
        "correctable": row.get("State") in pl.ON_ARCHIVE_STATES,
        "withdrawable": row.get("State") == "processed",
        "withdrawn": row.get("State") == pl.WITHDRAWN,
        # A correction waiting for process: the state it will return to.
        "returns_to": settled_state(row) if row.get("State") == pl.CORRECTED else "",
        "derives": row.get("State") in pl.DERIVED_STATES,
        "claude_note": claude_note(row.get("Notes", "")),
        # Its item on the Internet Archive, once it has one.
        "archive_url": pl.archive_url((row.get("ArchiveId") or "").strip()),
    }
    if rows is not None:
        view["published"] = [summary(r) for r in published_for_camera(row, rows)]
        by_id = {r["FileID"]: r for r in rows}
        rated = duplicates.levels(row, rows)
        view["duplicates"] = [{**summary(by_id[i]), **rated[i]}
                              for i in duplicates.suspected(row) if i in by_id]
    return view


def published_for_camera(row: dict, rows) -> list:
    """Other records on the Archive for the same camera (make + model, matched as
    loosely as duplicates are: 'OM-10' = 'OM10'), newest-published last. A Model
    of `Various` names no camera, so it matches nothing."""
    key = duplicates.model_key(row)
    if key is None or key[1] == "various":
        return []
    return sorted((r for r in rows
                   if r is not row and r.get("State") in pl.ON_ARCHIVE_STATES
                   and duplicates.model_key(r) == key),
                  key=lambda r: (r.get("ArchiveUploaded", ""), r["FileID"]))


def summary(row: dict) -> dict:
    return {c: row.get(c, "") for c in ("FileID", "RawPath", "State", "Pages", "DocType",
                                        "Title", "PublishedPath", "ArchiveId")}


def claude_note(notes: str) -> str:
    """Claude's segment of Notes (written by `identify --note`), or ""."""
    for segment in (notes or "").split(" | "):
        if segment.strip().startswith("claude:"):
            return segment.strip()[len("claude:"):].strip()
    return ""


def metadata(rows) -> dict:
    """Vocabularies for the form's dropdowns and suggestion lists."""
    tax = pl._taxonomy()
    models = {}
    if tax.ok:
        for make, entries in tax.models_by_make.items():
            models.setdefault(make, set()).update(disp for disp, *_ in entries)
    for r in rows:
        if r.get("Manufacturer"):
            models.setdefault(r["Manufacturer"], set())
            if r.get("Model"):
                models[r["Manufacturer"]].add(r["Model"])
    return {
        "states": pl.STATES,
        # The doc types whose own fields (IssueDate; Lesson…) the form shows.
        "issue_doc_types": pl.ISSUE_DOC_TYPES,
        "lesson_doc_types": [course_lessons.DOCTYPE],
        # Never offered in the State dropdown: process (or a correction) sets them.
        "pipeline_states": list(pl.HAS_ARCHIVE_ITEM_STATES),
        "product_types": pl.PRODUCT_TYPES,
        "doc_types": [[slug, display] for slug, display, *_ in pl.DOC_TYPES],
        "series": [[s, pl.SERIES_DISPLAY[s]] for s in pl.SERIES],
        "sources": pl.SOURCES,
        "makes": sorted(models, key=str.lower),
        "models_by_make": {m: sorted(v, key=str.lower) for m, v in models.items()},
        "editable": EDITABLE,
        "derived": DERIVED,
        "actions": list(ACTIONS),
    }


# --------------------------------------------------------------------------- #
# Editing
# --------------------------------------------------------------------------- #

def registry():
    """The repo's make and product records, or None when the app can't find
    the checkout (config.json's repo_path, as process uses)."""
    try:
        root = config.repo_root()
    except config.ConfigError:
        return None
    if not root or not os.path.isdir(os.path.join(root, site_records.PRODUCTS_DIR)):
        return None
    return site_records.Registry(root)


def apply_edit(row: dict, fields: dict, action: str = "save", records=None):
    """Apply a form submission to `row` in place. Returns warnings (a list of str).
    Raises EditError when the edit can't be made at all. `records` (a
    site_records.Registry) fills a blank Products on confirm and correct."""
    if action not in ACTIONS:
        raise EditError(f"unknown action {action!r}")
    # A correction: the row is on IA, so its State is not the form's to change.
    correcting = row.get("State") in pl.ON_ARCHIVE_STATES
    if action in ("withdraw", "restore"):
        return _withdraw_or_restore(row, fields, action)
    if action == "correct" and not correcting:
        raise EditError(f"{row['FileID']} is {row.get('State')}: only a row on the "
                        "Internet Archive can be corrected")
    if row.get("State") in READ_ONLY_STATES and action != "correct":
        raise EditError(f"{row['FileID']} is {row['State']}: read-only "
                        "(its metadata is already on the Internet Archive)", status=409)
    if correcting and action not in ("save", "correct"):
        raise EditError(f"{row['FileID']} is on the Internet Archive ({row['ArchiveId']}): "
                        "it stays corrected until process sends the correction", status=409)
    if not isinstance(fields, dict):
        raise EditError("fields must be an object")

    derives = row.get("State") in pl.DERIVED_STATES     # decided by the state *before*
    warnings = []
    for col in EDITABLE:
        if col not in fields or (correcting and col == "State"):
            continue
        value = "" if fields[col] is None else str(fields[col]).strip()
        if col == "IssueDate" and value:
            if pl.parse_issue_date(value)[0]:
                value = pl.issue_slug(value)
            else:
                warnings.append(f"IssueDate {value!r} isn't a date (e.g. 1975-0910)")
        if col == "Products":
            value = normalise_products(value)
        row[col] = value

    if correcting and row.get("NewFilename") and row.get("ArchiveId"):
        wanted = wanted_file(row["ArchiveId"])
        if pl.normalise_filename(row["NewFilename"]) != wanted:
            raise EditError(f"a published PDF is named after its item: New filename can only "
                            f"be {wanted.removesuffix('.pdf')!r} (another name needs a new item)")
    if correcting:
        state = pl.CORRECTED
    else:
        state = ACTIONS[action] or row.get("State", "")
        if state not in pl.STATES:
            raise EditError(f"unknown State {state!r}")
        if state in pl.ON_ARCHIVE_STATES:
            raise EditError(f"{state} is set by process, not by hand")
        if state == pl.WITHDRAWN:
            raise EditError("a row is withdrawn with the Withdraw button, once processed")
    row["State"] = state

    if records is not None and state in ("ready", pl.CORRECTED) and not row.get("Products"):
        row["Products"] = site_records.join_products(records.suggest(row)[0])
    warnings += vocabulary_warnings(row)
    if derives:
        pl.derive_row(row)
    else:
        for col in pl.OVERRIDES:
            if pl.override(row, col):
                row[col] = pl.override(row, col)
    return warnings


def normalise_products(value: str) -> str:
    """Products as typed: ids split on commas, deduplicated, ", "-joined. An id
    is a product record's path under data/products/ (`nikon/f2`)."""
    ids = site_records.product_ids({"Products": value})
    bad = [i for i in ids if not site_records.ID_PATTERN.fullmatch(i)]
    if bad:
        raise EditError(f"Products: {', '.join(bad)} isn't a product id "
                        "(make/model, lowercase, as in data/products/nikon/f2.md)")
    return site_records.join_products(ids)


def products_view(row: dict, draft: dict, records) -> tuple:
    """(each product the draft will be listed under, warnings). A blank
    Products shows what confirming would fill in."""
    if records is None:
        return [], ["can't find the repaircameras.org checkout (repo_path in config.json), "
                    "so Products can't be worked out or checked"]
    suggested, unresolved = records.suggest(draft)
    ids = site_records.product_ids(draft) or suggested
    head = records.headline(draft)
    warnings = [f"no product record matches {name} in Cameras covered: add its id to "
                "Products by hand if it has one" for name in unresolved]
    shown = []
    for i, pid in enumerate(ids):
        record = records.products.get(pid)
        new = record is None and i == 0 and head is not None and head["id"] == pid
        if record is None and not new:
            warnings.append(f"Products: {pid} has no record in data/products/, and only "
                            "the headline (Manufacturer + Model) gets one made")
        shown.append({"id": pid, "new": new, "known": record is not None,
                      "productType": (record or {}).get("productType", "")})
    if draft.get("Products") and head and ids[0] != head["id"]:
        warnings.append(f"Products leads with {ids[0]}, but Manufacturer + Model name "
                        f"{head['id']}: clear Products to work it out again")
    if (head and not head["new_product"] and row.get("State") in pl.ON_ARCHIVE_STATES
            and draft.get("ProductType") != row.get("ProductType")):
        old = records.products[head["id"]].get("productType")
        wanted = site_records.product_type(draft)
        if old != wanted:
            warnings.append(f"sending this correction makes {head['id']} a {wanted} "
                            f"product (it's {old}): every document listing it moves too")
    return shown, warnings


def _withdraw_or_restore(row: dict, fields: dict, action: str) -> list:
    """Withdraw a processed row (State withdrawn, the reason in Notes), or
    restore a withdrawn one to where its dates say it was."""
    state = row.get("State")
    if action == "withdraw":
        if state != "processed":
            raise EditError(f"{row['FileID']} is {state}: only a processed row can be "
                            "withdrawn", status=409)
        if not isinstance(fields, dict) or not str(fields.get("Notes") or "").strip():
            raise EditError("say why in Notes: which copy replaces it")
        row["Notes"] = str(fields["Notes"]).strip()
        row["State"] = pl.WITHDRAWN
    else:
        if state != pl.WITHDRAWN:
            raise EditError(f"{row['FileID']} is {state}: only a withdrawn row can be "
                            "restored", status=409)
        row["State"] = settled_state(row)
    return []


def vocabulary_warnings(row: dict) -> list:
    allowed = {"ProductType": pl.PRODUCT_TYPES,
               "DocType": [slug for slug, *_ in pl.DOC_TYPES],
               "Series": pl.SERIES,
               "Source": pl.SOURCES}
    return [f"{col} {row[col]!r} is not one of the listed values"
            for col, options in allowed.items() if row.get(col) and row[col] not in options]


def preview(row: dict, fields: dict, rows) -> dict:
    """What saving `fields` would produce, without saving anything."""
    draft = dict(row)
    action = "correct" if row.get("State") in pl.ON_ARCHIVE_STATES else "save"
    warnings = apply_edit(draft, fields, action)
    products, notes = products_view(row, draft, registry())
    warnings += notes
    # Any other live row, not just those with a claim: worth knowing early.
    for why in clashes.clashes(draft, rows, among=None):
        warnings.append(f"{why} — set a New filename")
    return {"derived": {c: draft.get(c, "") for c in DERIVED},
            "generated": generated(row, draft),
            "derives": row.get("State") in pl.DERIVED_STATES,
            "products": products,
            "warnings": warnings}


def generated(row: dict, draft: dict) -> dict:
    """Each overridable column as it would be WITHOUT its override: what the
    edit page's Title field compares against to tell an edit from the default.
    A row that derives builds it from the draft's keys; a frozen row's is its
    saved value, since nothing would regenerate it."""
    if row.get("State") not in pl.DERIVED_STATES:
        return {col: row.get(col, "") for col in pl.OVERRIDES}
    plain = {**draft, **{o: "" for o in pl.OVERRIDES.values()}}
    pl.derive_row(plain, cols=list(pl.OVERRIDES))
    return {col: plain.get(col, "") for col in pl.OVERRIDES}


def save_edit(file_id: str, fields: dict, action: str) -> dict:
    """Load, edit one record, save (merging with concurrent writers)."""
    store, rows = open_library()
    row = find(rows, file_id)
    draft = dict(row)                     # refused edits leave the row as it was
    warnings = apply_edit(draft, fields, action, records=registry())
    if draft.get("State") == "ready":
        taken = clashes.clashes(draft, rows)
        if taken:
            raise EditError("can't be ready: " + "; ".join(taken)
                            + " — set a New filename first", status=409)
    row.update(draft)
    duplicates.refresh(rows)              # a changed make/model/state moves the suggestions
    store.save(rows)
    return {**record_view(row, rows), "warnings": warnings}


# --------------------------------------------------------------------------- #
# The PDF
# --------------------------------------------------------------------------- #

def pdf_path(row: dict) -> str:
    """Absolute path of the record's raw PDF, guaranteed to be inside INCOMING."""
    root = os.path.realpath(pl.INCOMING)
    path = os.path.realpath(os.path.join(root, row.get("RawPath", "")))
    if not path.startswith(root + os.sep) or not os.path.isfile(path):
        raise EditError(f"no PDF for {row['FileID']}", status=404)
    return path
