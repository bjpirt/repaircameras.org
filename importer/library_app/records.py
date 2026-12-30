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
  * Products (what the document covers, headline first) and RelatedProducts
    (what it's useful for) hold product ids, or proposals "(Make, Model, type)"
    for products with no record (pipeline/site_records.py). Confirming (or
    correcting) a row makes each proposal a record and puts its id in its place.
    A row's make, model and type are its headline's, read from the records and
    never stored (`product`).
"""

import os

import clashes
import course_lessons
import duplicates
import process_library as pl
from pipeline import config, product_specs, site_records
from pipeline.archive import settled_state
from pipeline.rename import wanted_file
from library_store import LibraryStore

EDITABLE = ["DocType", "Series", "Source", "IssueDate", "Lesson", "LessonPart", "LessonTitle",
            "TitleOverride", "AuthorOverride", "DescriptionOverride", "NewFilename",
            "Products", "RelatedProducts", "Notes", "State"]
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
# Columns the table page needs; the full row is fetched per record. Make, Model
# and ProductType are added to each, worked out from its headline (`product`).
TABLE_COLUMNS = ["FileID", "RawPath", "State", "DocType", "Source", "Title", "ArchiveId",
                 "Pages", "DuplicateOf", "Notes"]
PRODUCT_KEYS = ("Manufacturer", "Model", "ProductType")


def product(row: dict, records=None) -> dict:
    """The row's make, model and type as the page shows them: its headline's
    (site_records.product_of), blank until its product is identified."""
    if records is None:
        records = registry()
    if records is None and not isinstance(site_records.headline_entry(row), tuple):
        return dict.fromkeys(PRODUCT_KEYS, "")      # an id needs the records to name it
    return dict(zip(PRODUCT_KEYS, site_records.product_of(row, records)))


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
    records = registry()
    return [table_row(r, rated.get(r["FileID"], {}), records) for r in rows]


def table_row(row: dict, rated: dict, records=None) -> dict:
    """One record as the table shows it. `rated` is its suspects' levels
    (duplicates.levels). The edit page uses it to tell whether a record it has
    just saved still matches the table's filter."""
    return {**{c: row.get(c, "") for c in TABLE_COLUMNS}, **product(row, records),
            "DuplicateLevels": {oid: v["level"] for oid, v in rated.items()}}


def record_view(row: dict, rows=None) -> dict:
    """The full row plus what the edit page needs to know about it. With `rows`,
    also a short summary of each suspected duplicate (from DuplicateOf)."""
    records = registry()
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
        "product": product(row, records),
        # About no product: once confirmed, a Library document
        "library": site_records.is_library(row),
        # What the filename suggests a new product's type is, for "Add a product"
        "identified_type": pl.identify_product_type(os.path.basename(row.get("RawPath") or "")),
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
        view["table_row"] = table_row(row, rated, records)
    return view


def published_for_camera(row: dict, rows) -> list:
    """Other records on the Archive for the same camera (make + model, matched as
    loosely as duplicates are: 'OM-10' = 'OM10'), newest-published last."""
    key = duplicates.model_key(row)
    if key is None:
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
    return {
        "states": pl.STATES,
        # The doc types whose own fields (IssueDate; Lesson…) the form shows.
        "issue_doc_types": pl.ISSUE_DOC_TYPES,
        "lesson_doc_types": [course_lessons.DOCTYPE],
        # Series only means something for these (the series records' docTypes).
        "series_doc_types": pl.SERIES_DOC_TYPES,
        # Never offered in the State dropdown: process (or a correction) sets them.
        "pipeline_states": list(pl.HAS_ARCHIVE_ITEM_STATES),
        "product_types": pl.PRODUCT_TYPES,
        # The styles, film and mounts each type can have, for the product forms
        "product_specs": product_specs.vocabulary(pl.PRODUCT_TYPES),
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
    the checkout (config.json's repo_path, as process uses). Read again only
    when a record file changes (site_records.current_registry)."""
    try:
        root = config.repo_root()
    except config.ConfigError:
        return None
    if not root or not os.path.isdir(os.path.join(root, site_records.PRODUCTS_DIR)):
        return None
    return site_records.current_registry(root)


def apply_edit(row: dict, fields: dict, action: str = "save", records=None,
               create: bool = True):
    """Apply a form submission to `row` in place. Returns warnings (a list of str).
    Raises EditError when the edit can't be made at all. `records` (a
    site_records.Registry) are the records the row's products are read from; on
    confirm and correct, with `create`, its proposals are made records."""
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
        if col in site_records.LISTS:
            value = normalise_products(value, col)
        row[col] = value

    if correcting and row.get("NewFilename") and row.get("ArchiveId"):
        wanted = wanted_file(row["ArchiveId"])
        if pl.normalise_filename(row["NewFilename"]) != wanted:
            raise EditError(f"a published PDF is named after its item: the Filename can only "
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

    if records is not None and state in ("ready", pl.CORRECTED):
        if create and site_records.proposals(row):
            try:
                made = site_records.realise_proposals(records.repo_root, row)
            except ValueError as e:
                raise EditError(f"can't make the proposed product: {e}")
            warnings += [f"made {path}" for path in made]
            records = site_records.current_registry(records.repo_root)
    warnings += vocabulary_warnings(row)
    if derives:
        pl.derive_row(row, registry=records)
    else:
        for col in pl.OVERRIDES:
            if pl.override(row, col):
                row[col] = pl.override(row, col)
    return warnings


def normalise_products(value: str, column: str = "Products") -> str:
    """A product list as typed: ids and proposals split on commas, each once,
    ", "-joined. An id is a product record's path under data/products/
    (`nikon/f2`); a proposal is (Make, Model, product-type)."""
    entries = site_records.parse_entries(value)
    for e in entries:
        if isinstance(e, tuple):
            if not (e[0] and e[1]):
                raise EditError(f"{column}: {site_records.format_entry(e)} needs a make and a "
                                "model: (Make, Model, product-type)")
            if e[2] not in pl.PRODUCT_TYPES:
                raise EditError(f"{column}: {site_records.format_entry(e)} needs a product type "
                                f"({', '.join(pl.PRODUCT_TYPES)})")
        elif not site_records.ID_PATTERN.fullmatch(e):
            raise EditError(f"{column}: {e} isn't a product id (make/model, lowercase, as in "
                            "data/products/nikon/f2.md) or a proposal (Make, Model, type)")
    return site_records.join_entries(entries)


def products_view(row: dict, draft: dict, records) -> tuple:
    """({column: each entry the draft lists}, warnings)."""
    if records is None:
        return {}, ["can't find the repaircameras.org checkout (repo_path in config.json), "
                    "so Products can't be worked out or checked"]
    warnings, shown = [], {}
    for col in site_records.LISTS:
        items = []
        for e in site_records.parse_entries(draft.get(col)):
            if isinstance(e, tuple):
                found = records.resolve_entry(e)
                if found:
                    warnings.append(f"{col}: {site_records.format_entry(e)} is {found}, which "
                                    "has a record: confirming uses it")
                items.append({"id": found or site_records.format_entry(e), "new": not found,
                              "known": bool(found), "productType": e[2]})
            else:
                record = records.products.get(e)
                if record is None:
                    warnings.append(f"{col}: {e} has no record in data/products/ — write it "
                                    "as (Make, Model, type) to make one")
                ptype = (record or {}).get("productType", "")
                specs = product_specs.read(record or {})
                items.append({"id": e, "new": False, "known": record is not None,
                              "productType": ptype, "specs": product_specs.form(specs),
                              "checked": product_specs.read_checked(record or {}),
                              "summary": product_specs.summary(ptype, specs)})
        shown[col] = items
    if site_records.has_headline(draft) and not shown["Products"]:
        warnings.append("no product yet: add what the document is about to Products, "
                        "its main product first")
    return shown, warnings


# --------------------------------------------------------------------------- #
# Products: finding, adding and reclassifying them while reviewing
# --------------------------------------------------------------------------- #

def _records():
    records = registry()
    if records is None:
        raise EditError("can't find the repaircameras.org checkout (repo_path in config.json)",
                        status=503)
    return records


def search_products(query: str, limit: int = 20) -> list:
    """Products whose id, make, model or an alias contain the query (folded),
    as [{id, name, productType}]."""
    records = _records()
    key = site_records.name_key(query)
    found = []
    for pid, record in records.products.items():
        make, model = records.names(pid)
        names = [pid, f"{make} {model}", *(record.get("aliases") or [])]
        if not key or any(key in site_records.name_key(n) for n in names):
            found.append({"id": pid, "name": f"{make} {model}",
                          "productType": record.get("productType", "")})
            if len(found) >= limit:
                break
    return found


def add_product(fields: dict) -> dict:
    """Make a product now (its record, and its make's when new), or find the one
    the name already means. Returns {id, made}."""
    records = _records()
    make = str(fields.get("make") or "").strip()
    model = str(fields.get("model") or "").strip()
    ptype = str(fields.get("productType") or "").strip()
    specs = fields.get("specs") or {}
    aliases = [a.strip() for a in str(fields.get("aliases") or "").split(",") if a.strip()]
    if not make or not model:
        raise EditError("a product needs a make and a model")
    try:
        pid, made = site_records.create_product(records.repo_root, make, model, ptype, aliases,
                                                product_specs.parse(ptype, specs))
    except ValueError as e:
        raise EditError(str(e))
    return {"id": pid, "made": made}


def set_product_type(fields: dict) -> dict:
    """Reclassify a product: the rows it heads take its new type when next saved
    or derived. `removed` names the specs its new type can't have."""
    records, pid = _known_product(fields)
    ptype = str(fields.get("productType") or "").strip()
    try:
        removed = site_records.set_product_type(records.repo_root, pid, ptype)
    except ValueError as e:
        raise EditError(str(e))
    return {"id": pid, "productType": ptype, "removed": removed}


def set_product_specs(fields: dict) -> dict:
    """Replace a product's styles, film, mounts, focal length and aperture."""
    records, pid = _known_product(fields)
    try:
        specs = site_records.set_specs(records.repo_root, pid, fields.get("specs") or {})
    except ValueError as e:
        raise EditError(str(e))
    return {"id": pid, "specs": product_specs.form(specs)}


def _known_product(fields: dict) -> tuple:
    records = _records()
    pid = str(fields.get("id") or "").strip()
    if pid not in records.products:
        raise EditError(f"no product {pid!r}", status=404)
    return records, pid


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
    allowed = {"DocType": [slug for slug, *_ in pl.DOC_TYPES],
               "Series": pl.SERIES,
               "Source": pl.SOURCES}
    return [f"{col} {row[col]!r} is not one of the listed values"
            for col, options in allowed.items() if row.get(col) and row[col] not in options]


def preview(row: dict, fields: dict, rows) -> dict:
    """What saving `fields` would produce, without saving anything."""
    draft = dict(row)
    action = "correct" if row.get("State") in pl.ON_ARCHIVE_STATES else "save"
    records = registry()
    warnings = apply_edit(draft, fields, action, records=records, create=False)
    products, notes = products_view(row, draft, records)
    warnings += notes
    missing = library_needs(draft)
    if missing and draft.get("State") not in clashes.SET_ASIDE_STATES:
        warnings.append(f"no product: list what it's about, or, if it's about no product, "
                        f"give it {' and '.join(missing)} to put it in the Library")
    # Any other live row, not just those with a claim: worth knowing early.
    for why in clashes.clashes(draft, rows, among=None):
        warnings.append(f"{why} — give it a different Filename")
    return {"derived": {c: draft.get(c, "") for c in DERIVED},
            "generated": generated(row, draft, records),
            "derives": row.get("State") in pl.DERIVED_STATES,
            "products": products,
            "product": product(draft, records),
            "library": site_records.is_library(draft),
            "warnings": warnings}


def filename_stem(path: str) -> str:
    """`film-cameras/Nikon/nikon-f3-repair-manual.pdf` -> `nikon-f3-repair-manual`:
    a filename as the edit page's Filename field shows it."""
    return os.path.splitext(os.path.basename(path or ""))[0]


def generated(row: dict, draft: dict, records=None) -> dict:
    """Each overridable column as it would be WITHOUT its override: what the
    edit page's Title field compares against to tell an edit from the default.
    `Filename` is the filename without a NewFilename (from the title, which
    keeps its own override). A row that derives builds them from the draft's
    keys; a frozen row's are its saved values, since nothing would regenerate them.
    `records` are the make and product records (registry() when None)."""
    if row.get("State") not in pl.DERIVED_STATES:
        return {**{col: row.get(col, "") for col in pl.OVERRIDES},
                "Filename": filename_stem(row.get("OutputPath"))}
    records = records or registry()
    plain = {**draft, **{o: "" for o in pl.OVERRIDES.values()}}
    pl.derive_row(plain, cols=list(pl.OVERRIDES), registry=records)
    unnamed = {**draft, "NewFilename": ""}
    pl.derive_row(unnamed, cols=["OutputPath"], registry=records)
    return {**{col: plain.get(col, "") for col in pl.OVERRIDES},
            "Filename": filename_stem(unnamed["OutputPath"])}


# A Library document has no product to name or describe it by (REQUIRED_FOR_LIBRARY).
LIBRARY_OVERRIDES = ["TitleOverride", "DescriptionOverride"]


def library_needs(row: dict) -> list:
    """The overrides a row about no product still needs before it can be
    confirmed into the Library; empty for any other row."""
    if not site_records.is_library(row):
        return []
    return [col for col in LIBRARY_OVERRIDES if not (row.get(col) or "").strip()]


def save_edit(file_id: str, fields: dict, action: str) -> dict:
    """Load, edit one record, save (merging with concurrent writers)."""
    store, rows = open_library()
    row = find(rows, file_id)
    draft = dict(row)                     # refused edits leave the row as it was
    warnings = apply_edit(draft, fields, action, records=registry())
    missing = library_needs(draft)
    if missing and draft.get("State") in ("ready", pl.CORRECTED):
        raise EditError(f"can't be {draft['State']}: it lists no product, so it goes in the "
                        f"Library, which needs {' and '.join(missing)} — or list its product")
    if draft.get("State") == "ready":
        taken = clashes.clashes(draft, rows)
        if taken:
            raise EditError("can't be ready: " + "; ".join(taken)
                            + " — give it a different Filename first", status=409)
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
