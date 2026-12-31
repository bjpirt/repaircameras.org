"""
identify.py — Claude identifies `new` rows: the `process_library.py identify` command.

Three operations, all driven by the `/identify` Claude Code skill
(.claude/skills/identify/SKILL.md):

  identify --list N        the next N `new` rows, as JSON for the agents to work on
                           (takes one library backup first: a batch of writes follows)
  identify --brief         the agents' instructions, generated from the pipeline's own
                           vocabularies so they can never drift from the code
  identify ID --set C=V …  write Claude's answer for one row: overwrite the key
                           columns, set State = guessed, re-derive Title etc., save
  identify --answers FILE --text [--dry-run] [--rename]
                           rewrite titles and descriptions (TitleOverride,
                           DescriptionOverride) on rows in any state, published
                           ones included; --dry-run prints them for review;
                           --rename lets an unpublished row's file take its new title
  identify --text --prepare DIR [--list N] [--ids FILE] …
                           prepare a run of that rewriting for the agents
                           (text_work.py): cover grids for checking which documents
                           are their maker's own, and batch files with each other
                           PDF's text or a contact sheet
  identify --text --prepare DIR --verdicts
                           the second pass, once the covers are judged: the factory
                           formula, Source = third-party, and batches for the rest
  identify --answers FILE  the same for many rows in one save (a JSON list of
                           {"FileID", "set": {col: value}, "note"})

`--products` (driven by `/identify-products`) works on product records instead of rows,
filling in the styles, film, mounts, focal lengths and apertures they lack: see
product_details.py.

`--quick` (driven by `/quick-identify`) is the filename-only variant: `--list`
gives just names (no pdfinfo) and skips rows already answered that way, `--brief`
says to judge from the name alone, and an answer touches only `new` rows and
leaves them `new` — marked `claude: from filename …` in Notes so the full
`/identify` and the reviewer know the values were identified without reading the PDF.

Each agent saves row by row through `--set`, so partial work survives and several
agents can write at once (library_store merges concurrent saves).

The rules for writing an answer (apply_answer):
  * only the key columns (IDENTIFIED_KEY_COLUMNS) and the overrides (TitleOverride,
    AuthorOverride, DescriptionOverride) can be set;
  * a non-blank value overwrites; a blank one never clears a cell;
  * only rows still `new` or `guessed` are touched — never one you've reviewed;
  * values outside the controlled vocabularies are written but warned about,
    matching how the old spreadsheet dropdowns behaved;
  * Claude's note replaces any earlier `claude: …` segment in Notes, keeping the
    others (dup:, content-dup of, your own).
"""

import json
import os
import random
import subprocess

import duplicates
import process_library as pl
import vocabularies

# `later` rows are parked by you: never listed unless asked for (--state later),
# and identifying one makes it guessed like any other.
IDENTIFIABLE_STATES = ("new", "guessed", "later")
# A filename-only answer never touches a row Claude has read (guessed), and
# leaves the row `new` so /identify still reads the PDF.
QUICK_STATES = ("new",)
QUICK_NOTE = "from filename"
# What an answer may write: the key columns, plus the overrides — the author when
# the document names one (derivation can't know it; see build_author), and a
# title/description when the generated wording would misdescribe the document.
SETTABLE = pl.IDENTIFIED_KEY_COLUMNS + list(pl.OVERRIDES.values())
NOTE_PREFIX = "claude: "
NOTE_SEPARATOR = " | "

# What each DocType and Series means, for the brief: the `hint` each one has in
# taxonomy/doc-types.json and data/series/ (the schema requires one), so adding a
# DocType forces a decision about how Claude should recognise it.
DOC_TYPE_HINTS = {d["slug"]: d["hint"] for d in vocabularies.DOC_TYPES}
SERIES_HINTS = {s["slug"]: s["hint"] for s in vocabularies.SERIES}


class IdentifyError(Exception):
    """A request that can't be applied; the message says why."""


# --------------------------------------------------------------------------- #
# Writing an answer
# --------------------------------------------------------------------------- #

def parse_assignments(items, settable=None) -> dict:
    """["DocType=article", "Notes=x=y"] -> {"DocType": "article", ...}; only the first '='
    splits, so values may contain '='. Only `settable` columns (SETTABLE by default)."""
    settable = settable or SETTABLE
    values = {}
    for item in items or []:
        col, sep, value = item.partition("=")
        if not sep:
            raise IdentifyError(f"expected COLUMN=VALUE, got {item!r}")
        values[col.strip()] = value.strip()
    unknown = [c for c in values if c not in settable]
    if unknown:
        raise IdentifyError(f"can't set {', '.join(unknown)} "
                            f"(settable: {', '.join(settable)})")
    return values


def vocabulary_warnings(values: dict) -> list:
    """Human-readable warnings for values outside the controlled vocabularies."""
    allowed = {
        "DocType": [slug for slug, *_ in pl.DOC_TYPES],
        "Series": pl.SERIES,
        "Source": pl.SOURCES,
    }
    warnings = []
    for col, options in allowed.items():
        v = values.get(col, "")
        if v and v not in options:
            warnings.append(f"{col} {v!r} is not one of: {', '.join(options)}")
    warnings += product_warnings(values)
    issue = values.get("IssueDate", "")
    if issue and not pl.parse_issue_date(issue)[0]:
        warnings.append(f"IssueDate {issue!r} isn't a date (expected e.g. 1975-0910)")
    return warnings


def product_warnings(values: dict) -> list:
    """Warnings for Products and RelatedProducts entries: an id with no record
    (write a proposal instead), or a proposal missing a part or with an unknown
    type, or one that matches a record (write its id)."""
    from pipeline import site_records
    try:
        registry = site_records.default_registry()
    except Exception:
        registry = None
    warnings = []
    for col in site_records.LISTS:
        for e in site_records.parse_entries(values.get(col)):
            if isinstance(e, tuple):
                shown = site_records.format_entry(e)
                if not (e[0] and e[1]) or e[2] not in pl.PRODUCT_TYPES:
                    warnings.append(f"{col}: {shown} should be (Make, Model, product-type)")
                elif registry is not None and registry.resolve_entry(e):
                    warnings.append(f"{col}: {shown} has a record: write its id, "
                                    f"{registry.resolve_entry(e)}")
                elif registry is not None and not registry.make_id(e[0]):
                    warnings.append(f"{col}: {shown} names a make with no record in "
                                    "data/makes/ (new make? check its spelling)")
            elif not site_records.ID_PATTERN.fullmatch(e):
                warnings.append(f"{col}: {e} isn't a product id or (Make, Model, type)")
            elif registry is not None and e not in registry.products:
                warnings.append(f"{col}: {e} has no record in data/products/: write it as "
                                "(Make, Model, product-type)")
    return warnings


def with_note(notes: str, text: str) -> str:
    """Notes with Claude's segment replaced by `text` (or removed if blank).
    A line break separates segments too (the app's Notes box lets you type one
    after Claude's note), so what you wrote on the next line is kept."""
    segments = [s.strip() for part in (notes or "").split(NOTE_SEPARATOR)
                for s in part.splitlines()
                if s.strip() and not s.strip().startswith(NOTE_PREFIX.strip())]
    if text.strip():
        segments.append(NOTE_PREFIX + text.strip())
    return NOTE_SEPARATOR.join(segments)


def quick_note(note: str = None) -> str:
    """Claude's note for a filename-only answer: always carries the marker."""
    return QUICK_NOTE + (f": {note.strip()}" if note and note.strip() else "")


def is_quick_answered(row: dict) -> bool:
    return any(s.strip().startswith(NOTE_PREFIX + QUICK_NOTE)
               for s in (row.get("Notes") or "").split(NOTE_SEPARATOR))


def apply_answer(row: dict, values: dict, note: str = None, quick: bool = False) -> dict:
    """Write Claude's answer into `row` in place. Returns {column: (before, after)}
    for everything that changed, derived columns included. `quick` (a filename-only
    answer) works on `new` rows only and leaves them `new`."""
    state = row.get("State", "")
    allowed = QUICK_STATES if quick else IDENTIFIABLE_STATES
    if state not in allowed:
        raise IdentifyError(f"{row['FileID']} is {state!r}; identify{' --quick' if quick else ''} "
                            f"only touches {' / '.join(allowed)} rows")
    if quick:
        note = quick_note(note)
    elif note is None and is_quick_answered(row):
        note = ""                    # read now: the filename-only marker no longer applies
    before = dict(row)
    for col, value in values.items():
        if not value:
            continue                              # a blank never clears a cell
        if col == "IssueDate":
            value = pl.issue_slug(value) or value
        row[col] = value
    if note is not None:
        row["Notes"] = with_note(row.get("Notes", ""), note)
    if not quick:
        row["State"] = "guessed"
    pl.derive_row(row)
    return {c: (before.get(c, ""), row[c]) for c in row if before.get(c, "") != row[c]}


def set_answer(file_id: str, values: dict, note: str = None, quick: bool = False) -> dict:
    """Load the library, apply the answer to one row, save. Returns the changes."""
    rows = pl.load_library()
    row = next((r for r in rows if r["FileID"] == file_id), None)
    if row is None:
        raise IdentifyError(f"no row with FileID {file_id}")
    changes = apply_answer(row, values, note, quick)
    duplicates.refresh(rows)              # a new make/model can match an existing row
    pl.save_library(rows)
    return changes


def read_answers(path: str, settable=None) -> list:
    """An answers file: a JSON list of {"FileID", "set": {col: value}, "note"}.
    Validated whole before anything is written; `settable` narrows the columns
    an answer may set (SETTABLE by default)."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as e:
        raise IdentifyError(f"can't read answers from {path}: {e}")
    if not isinstance(data, list):
        raise IdentifyError(f"{path}: expected a JSON list of answers")
    answers = []
    for i, item in enumerate(data):
        if not isinstance(item, dict) or not item.get("FileID") \
                or not isinstance(item.get("set", {}), dict):
            raise IdentifyError(f"{path}: answer {i} needs a FileID and a \"set\" object")
        # JSON null means "no value", like an omitted key — never the text "None".
        values = parse_assignments((f"{k}={'' if v is None else v}"
                                    for k, v in item.get("set", {}).items()), settable)
        answers.append((item["FileID"], values, item.get("note")))
    return answers


def set_answers(answers: list, quick: bool = False) -> tuple:
    """Apply many answers with one load and one save. A row that can't take its
    answer (gone, or no longer in an identifiable state) is skipped, not fatal:
    returns (saved FileIDs, {FileID: reason})."""
    rows = pl.load_library()
    by_id = {r["FileID"]: r for r in rows}
    saved, skipped = [], {}
    for file_id, values, note in answers:
        row = by_id.get(file_id)
        if row is None:
            skipped[file_id] = "no row with this FileID"
            continue
        try:
            apply_answer(row, values, note, quick)
        except IdentifyError as e:
            skipped[file_id] = str(e)
            continue
        saved.append(file_id)
    if saved:
        duplicates.refresh(rows)
        pl.save_library(rows)
    return saved, skipped


# --------------------------------------------------------------------------- #
# Rewriting titles and descriptions (--answers --text)
# --------------------------------------------------------------------------- #

# What a text answer sets. Nothing else, so it can go to a row in any state.
# What a text answer may set: the title and description, and Source — to mark a
# document the library had as its maker's own as third-party
TEXT_COLUMNS = ("TitleOverride", "DescriptionOverride", "Source")
# Rows a text answer can't go to: set aside (never published) or withdrawn.
TEXT_REFUSED_STATES = ("error", "out-of-scope", "duplicate", "multifile", pl.WITHDRAWN)


def apply_text(row: dict, values: dict, note: str = None, rename: bool = False) -> dict:
    """Write a new title and/or description (or Source) into `row` in place, by the app's
    editing rules (library_app.records.apply_edit): a row on the Internet Archive
    is corrected, as the app's Reopen and Save do, so `process` sends the change;
    any other keeps its State. An unpublished row keeps its filename: the title
    names the file, so the current name is pinned in NewFilename — unless
    `rename`, when the file takes the new title's name. Returns
    {column: (before, after)}."""
    from library_app import records         # the app imports this package's modules

    unknown = [c for c in values if c not in TEXT_COLUMNS]
    if unknown:
        raise IdentifyError(f"a text answer sets only {', '.join(TEXT_COLUMNS)}, "
                            f"not {', '.join(unknown)}")
    state = row.get("State", "")
    if state in TEXT_REFUSED_STATES:
        raise IdentifyError(f"{row['FileID']} is {state!r}: set aside, so not rewritten")
    fields = {c: v for c, v in values.items() if v}
    if fields.get("Source") and fields["Source"] not in pl.SOURCES:
        raise IdentifyError(f"{row['FileID']}: Source must be one of {', '.join(pl.SOURCES)}")
    if not fields and note is None:
        raise IdentifyError(f"{row['FileID']}: nothing to write")
    if "TitleOverride" in fields and not rename and not (row.get("ArchiveId") or "").strip() \
            and not (row.get("NewFilename") or "").strip():
        fields["NewFilename"] = os.path.splitext(os.path.basename(pl.build_output_path(row)))[0]
    if note is not None:
        fields["Notes"] = with_note(row.get("Notes", ""), note)
    action = "correct" if state in pl.ON_ARCHIVE_STATES else "save"
    draft = dict(row)
    try:
        records.apply_edit(draft, fields, action)
    except records.EditError as e:
        raise IdentifyError(f"{row['FileID']}: {e}")
    missing = records.library_needs(draft)
    if missing and draft.get("State") in ("ready", pl.CORRECTED):
        raise IdentifyError(f"{row['FileID']}: a Library document needs {' and '.join(missing)}")
    changes = {c: (row.get(c, ""), draft[c]) for c in draft if row.get(c, "") != draft[c]}
    row.update(draft)
    return changes


def set_text_answers(answers: list, dry_run: bool = False, rename: bool = False) -> tuple:
    """Apply many text answers with one load and one save (or none, with
    `dry_run`). Returns ([(row before, changes)], {FileID: reason skipped})."""
    rows = pl.load_library()
    by_id = {r["FileID"]: r for r in rows}
    done, skipped = [], {}
    for file_id, values, note in answers:
        row = by_id.get(file_id)
        if row is None:
            skipped[file_id] = "no row with this FileID"
            continue
        before = dict(row)
        try:
            changes = apply_text(row if not dry_run else dict(row), values, note, rename)
        except IdentifyError as e:
            skipped[file_id] = str(e)
            continue
        done.append((before, changes))
    if done and not dry_run:
        print(f"identify: library backed up to {pl.backup_library('pre-text')}")
        pl.save_library(rows)
    return done, skipped


def text_review(done: list) -> str:
    """The changes as Markdown, one section per row, for reviewing before they're
    written."""
    out = [f"# Titles and descriptions: {len(done)} row(s)\n"]
    for before, changes in done:
        out.append(f"## {before.get('Title') or before['FileID']}\n")
        out.append(f"`{before['FileID']}` · {before.get('State')} · {before.get('Pages') or '?'} "
                   f"page(s) · `{before.get('RawPath')}`\n")
        for col, label in (("Title", "Title"), ("Description", "Description")):
            old, new = changes.get(col, (before.get(col, ""), before.get(col, "")))
            out.append(f"- **{label}**: {new}" if old == new
                       else f"- **{label}**: ~~{old}~~ → {new}")
        if "Source" in changes:
            out.append(f"- **Source**: {changes['Source'][0] or '(blank)'} → {changes['Source'][1]}")
        if "Author" in changes:
            out.append(f"- **Author**: {changes['Author'][0] or '(blank)'} → "
                       f"{changes['Author'][1] or '(blank)'}")
        if "State" in changes:
            out.append(f"- **State**: {changes['State'][0]} → {changes['State'][1]} "
                       "(process sends the correction to the Internet Archive)")
        if "NewFilename" in changes:
            out.append(f"- **Filename kept**: {changes['NewFilename'][1]}")
        note = claude_note(changes["Notes"][1]) if "Notes" in changes else ""
        if note:
            out.append(f"- **Note**: {note}")
        out.append("")
    return "\n".join(out)


def claude_note(notes: str) -> str:
    """Claude's segment of Notes, without its prefix."""
    for seg in (notes or "").split(NOTE_SEPARATOR):
        if seg.strip().startswith(NOTE_PREFIX):
            return seg.strip()[len(NOTE_PREFIX):].strip()
    return ""


# --------------------------------------------------------------------------- #
# Listing work
# --------------------------------------------------------------------------- #

def pdf_info(path: str) -> dict:
    """Title/Subject from the PDF's own Info dictionary, when it has them."""
    try:
        out = subprocess.run(["pdfinfo", path], capture_output=True, text=True,
                             timeout=30, errors="replace").stdout
    except (OSError, subprocess.SubprocessError):
        return {}
    info = {}
    for line in out.splitlines():
        key, _, value = line.partition(":")
        if key in ("Title", "Subject") and value.strip():
            info[key] = value.strip()
    return info


def rows_to_identify(rows, limit: int, only: str = None, product_type: str = None,
                     quick: bool = False, exclude: str = None,
                     no_duplicates: bool = False, state: str = "new") -> list:
    """The next `limit` rows in `state` (new; guessed to identify them again; later
    for rows you parked),
    in RawPath order so batches are predictable.

    `product_type` matches the type of the row's current headline product, which
    on a new row is only what the filename identified — so it narrows the batch,
    it doesn't vouch for it.
    `quick` leaves out rows already answered from their filename, so a
    /quick-identify run resumes where it stopped. `exclude` leaves out rows whose
    filename contains it (case ignored), e.g. a repairer's notes to do separately.
    `no_duplicates` leaves out rows with a suspected duplicate (DuplicateOf), which
    may well be set aside rather than needing reading.
    """
    todo = [r for r in rows if r.get("State") == state
            and not (quick and is_quick_answered(r))
            and not (no_duplicates and r.get("DuplicateOf"))
            and not (exclude and exclude.lower()
                     in os.path.basename(r.get("RawPath", "")).lower())
            and (not only or only.lower() in r.get("RawPath", "").lower())
            and (not product_type or pl.row_product(r)[2] == product_type)]
    return sorted(todo, key=lambda r: r["RawPath"])[:limit]


def work_item(row: dict) -> dict:
    path = os.path.join(pl.INCOMING, row["RawPath"])
    return {
        "FileID": row["FileID"],
        "RawPath": row["RawPath"],
        "path": path,
        "Pages": row.get("Pages", ""),
        "current": {c: row.get(c, "") for c in SETTABLE},
        "pdf_info": pdf_info(path),
    }


def quick_work_item(row: dict) -> dict:
    """Just the name and the current values: all a filename-only answer uses,
    kept small because a run lists thousands."""
    return {
        "FileID": row["FileID"],
        "RawPath": row["RawPath"],
        "current": {c: row[c] for c in SETTABLE if row.get(c)},
    }


# --------------------------------------------------------------------------- #
# The brief
# --------------------------------------------------------------------------- #

def example_rows(rows, n: int = 25, seed: int = 7) -> list:
    """Reviewed rows to show as examples — at most 3 per DocType, so the
    examples cover the vocabulary rather than repeating service manuals."""
    reviewed = [r for r in rows if r.get("State") in ("ready",) + pl.ON_ARCHIVE_STATES
                and r.get("Products")]
    random.Random(seed).shuffle(reviewed)
    picked, per_type = [], {}
    for r in reviewed:
        dt = r.get("DocType", "")
        if per_type.get(dt, 0) >= 3:
            continue
        per_type[dt] = per_type.get(dt, 0) + 1
        picked.append(r)
        if len(picked) >= n:
            break
    return picked


QUICK_INTRO = """# Identifying camera-repair PDFs from their filenames

For each row you're given, work out what the document is **from its path alone**
— the filename and the folders above it — and write your answers into the
library. Don't open the PDFs: this is a first pass that leaves the row `new`,
so `/identify` still reads every document later and a human reviews it after
that. The current values are what the pipeline identified from the filename: keep what's
right, fix what's wrong, fill what's blank.
"""

QUICK_READING = """## Reading a path
- A folder is often the make (`Nikon/…`), sometimes a collection or uploader
  (`s3-upload/learncamerarepair.com/…`): use it only when it is clearly a make.
- Filenames are written every which way: `Nikon Afs VR70 300F45G`,
  `EF200MMF18 600MMF4`, `nikonos+II++`. Expand them into house style (below)
  when you're confident what they mean; leave the field out when you aren't.
- Descriptive words name the DocType: `service manual`, `repair manual`, `parts
  list`, `exploded`, `wiring`; `repair article (Camera Craftsman)` → `article` with
  Series `camera-craftsman`.
  No such word: leave DocType out rather than guess.
- Copy suffixes (`(2)`, `copy`) and scan numbers mean nothing.
- Only set what the name supports. An empty answer (no `set`) is fine and still
  marks the row as looked at.
"""

QUICK_OUT_OF_SCOPE = """## Out of scope
Only repair documents are published. When the name says it's something else —
`instructions`, `owner's manual`, `user manual`, `brochure`, `price list` —
still fill what you can, and start the note with `suggests out-of-scope: owner's
manual` (or `brochure`, …).
"""

QUICK_WRITING = """## Writing your answers
Write a JSON file of answers, then apply it — every 50 rows or so, so your
progress is saved as you go:
```
[
 {{"FileID": "1a2b3c4d5e6f",
   "set": {{"DocType": "repair-manual",
           "Products": "(Nikon, AF-S VR 70-300mm f/4.5-5.6G, lenses)"}},
   "note": "lens-headline"}},
 {{"FileID": "…", "set": {{}}}}
]
```
```
uv run python process_library.py identify --quick --answers <file.json>
```
- Columns you may set: {settable}. Omit any you have no value for (a blank never
  clears anything). Products is what the document is about, as in the fields
  below: an id when `data/products/` has the product, else a proposal. Only when
  the name settles the model: a make alone goes in the note (`make: Contax`).
- `note` is optional: one short line for the reviewer — flags (`lens-headline`,
  `new-make`, `suggests out-of-scope: …`) and anything you're unsure of. The
  command marks every answer `from filename` by itself.
- It prints a warning for values outside the vocabularies (fine if you're sure;
  fix typos) and skips rows that are no longer `new` — just carry on.
"""


# A name can't show that a document is about no product, nor give its printed
# title and a description, so a filename-only pass only flags the likely ones.
QUICK_LIBRARY = """\
  - A name that plainly says the document is general, about no product (`How It
    Works - Shutter Designs`, `Lens Serial Numbers`): leave Products out and note
    `library?`. /identify confirms it from the document and writes its title and
    description."""


def build_brief(rows, quick: bool = False) -> str:
    doc_types = "\n".join(
        f"  - `{slug}` ({display}): {DOC_TYPE_HINTS.get(slug, '')}"
        for slug, display, *_ in pl.DOC_TYPES)
    series = "\n".join(f"  - `{slug}` ({pl.SERIES_DISPLAY[slug]}): {SERIES_HINTS.get(slug, '')}"
                       for slug in pl.SERIES)
    examples = "\n".join(
        f"  - `{os.path.basename(r['RawPath'])}` → "
        + json.dumps({c: r[c] for c in SETTABLE if r.get(c)}, ensure_ascii=False)
        for r in example_rows(rows))
    intro = QUICK_INTRO if quick else """# Identifying camera-repair PDFs

For each row you're given, work out what the document is and write your answer
into the library with one command. The current values were identified from the filename: often
wrong or blank, so trust the document, not them.
"""
    reading = QUICK_READING if quick else """## Reading a document
- `pdftotext -f 1 -l 3 -layout "<path>" -` (most files are scans with no text layer).
- Render page 1 and look at it:
  `pdftoppm -f 1 -l 1 -singlefile -png -scale-to 800 "<path>" <scratch>/<FileID>-p1`
- When page 1 isn't enough (blank cover, contents page), render up to 4 more pages.
"""
    out_of_scope = QUICK_OUT_OF_SCOPE if quick else """## Out of scope
Only repair documents are published. An owner's/instruction manual, a sales
brochure or a price list: still answer as best you can, and start the note with
`suggests out-of-scope: owner's manual` (or `brochure`, `price list`, …). A file
you can't open or read: start it with `suggests error: unreadable`. The reviewer
marks either.
"""
    writing = (QUICK_WRITING.format(settable=", ".join(SETTABLE)) if quick else """## Writing your answer — immediately after each document
```
uv run python process_library.py identify <FileID> \\
    --set DocType=service-manual Source=official Products=pentax/67ii \\
    --note "low confidence: Source"
```
- Quote values with spaces: `Products="(Canon, EOS 1N RS, film-cameras)"`. Omit a field you have no value for
  (a blank never clears anything).
- `--note` is one short line for the human reviewer: flags (`lens-headline`,
  `new-make`, `multiple-documents`, `suggests out-of-scope: …`, `suggests error: …`) and any field you're
  unsure of. Omit it when there's nothing to say.
- A warning about vocabulary is fine to accept if you're sure; fix typos.
""")
    library = QUICK_LIBRARY if quick else """\
  - A document about no product at all — a general book, article, guide or table
    (bellows-making, how shutters work, lens serial numbers) — goes in the site's
    Library: leave Products empty, and set TitleOverride and DescriptionOverride
    (below), which it can't be confirmed without. Note `library: <why>`. Don't
    use this for one about a single make's products: find the product. The
    DocType still says what it is (`book`, `article`, `guide`, `reference`…)."""
    return f"""{intro}
{reading}
## Fields
- **DocType**: what the document *is*, whoever published it:
{doc_types}
- **Series**: only for a document that belongs to one of these publications or
  courses — leave it out otherwise:
{series}
- **Source**: {' or '.join(f'`{s}`' for s in pl.SOURCES)} (made by the camera's
  manufacturer or its service organisation, or not); leave unset if you can't tell.
- **IssueDate**: only for a whole issue (DocType `issue`): `YYYY-MM`, or
  `YYYY-MMMM` for a two-month issue (November–December 1957 = `1957-1112`).
- **Lesson / LessonPart / LessonTitle**: only for DocType `lesson` (Series
  `national-camera`).
  `Lesson` is the number (`13`, or `16-17` for a double lesson; blank for an
  unnumbered course booklet). `LessonPart` is which part of the lesson the file is
  (`Text`, `Study Procedures`, `Assignment`, `Vocabulary`, `Supplement`, or what
  it says, e.g. `Instamatic 100 Supplement`). `LessonTitle` is the lesson's subject
  as printed (`35mm Disassembly Technique`) — often only on the lesson's text, so
  write it when the page names it. List cameras in Products only when the part is
  about particular ones (an `Instamatic 100 Supplement`).
- **Products**: what the document is about. Its first product is the main one:
  it names the document (`Nikon F3 Repair Manual`) and gives its make and type, so
  identifying a document means finding that product. Then every other product it
  documents (an F2 manual that also covers the F2AS; a camera manual's own lenses
  and finders). Leave it out for a whole issue, or a lesson unless it's about
  particular cameras. Each entry is:
  - an id, when `data/products/<make>/<model>.md` has the product (`nikon/f3`; a
    record's `aliases` list its other names, and makes' records in `data/makes/`
    map Fujica→Fuji, Nikkormat→Nikon);
  - or a proposal, `(Make, Model, product-type)`, made into a record when the row is
    confirmed: `(Nikon, F3HP, film-cameras), nikon/f3`. The make as its record names
    it (a new make is fine: say so in the note); the model as printed, in house style
    (`OM-1`, `EOS 1N RS`, `KR-10M`, `67II`); the type one of
    {', '.join(f'`{p}`' for p in pl.PRODUCT_TYPES)}.
    `digital-cameras` only for a digital body, `cine-cameras` for movie cameras (a
    cine *projector* is `projectors`). `shutters` is a leaf shutter as a unit
    (Compur, Prontor, Copal, Seikosha), its make the shutter's maker; a camera
    manual that covers its shutter is about the camera. `camera-accessories`: motor
    drives, winders, finders, backs, bellows, grips. `darkroom`: enlargers,
    processors, timers. `tools`: collimators, testers.
  - Anything that isn't a camera body or lens (motor drive, finder, flash, meter,
    shutter, projector…) is its OWN product (`MD-3`, `DP-3`, `SB-600`, `Compur 1`),
    never the body it fits; the bodies it fits go in RelatedProducts. Note
    `standalone-accessory` when it fits no particular body.
  - A lens is its own product, `lenses`, its model the designation as printed
    (`EF 135mm f/2.8 SF`, `AF-S 28-70mm f/2.8D IF`). Note `lens-headline`.
  - A document about several products equally: put the most representative first.
{library}
- **RelatedProducts**: products the document is useful for but doesn't document —
  the bodies a motor drive, flash, finder or meter fits. Ids or proposals, as above.
- **AuthorOverride**: only when the document names who wrote it and that isn't the
  camera's manufacturer or a journal — a guide or article by a person or a third
  party (`Mel Parker Jones`, `Daniel R. Mitchell`, `Rangefinderforum`). Write the
  name as printed. Otherwise omit it: the author is generated from the main
  product's make or the publication. Two authors are always spelled one way:
  `Rick Oleson` (his notes and BrightScreen sheets) and `ProSeal` (its light seal
  kits, titled for it: `ProSeal Canon Canonet Light Seal Installation Guide`).
  Rick Oleson's name never goes in a title or description (the site shows the
  author): a note on a product is titled `<Product> Service Note: <Topic>`
  (`Mamiya M645 Service Note: Frame Counter`; no topic when it has no single
  subject), a Library note by its printed title alone (`Nikkor AI Conversion`), and
  its description is one sentence on what the pages are and the job they help
  with, never the fix itself.
- **TitleOverride / DescriptionOverride**: rarely. The title and description are
  generated from the fields above (`Nikon F3 Repair Manual`, `Repair Manual for the
  Nikon F3`), which keeps the library consistent — so fix a field rather than
  override. Set one only when the generated text would misdescribe the document
  even with every field right: it's in another language (`Nikon F3 Repair Manual
  (Russian)`), it's an update or supplement to another manual, or it covers
  something the fields can't express. Write the full title/description, in the
  same style as the generated one, and say why in the note. A Library document
  (no product) always needs both: the title as printed on it (`Replacement Bellows
  for Folding Cameras`), and a one-sentence description of what it covers.

{out_of_scope}
{writing}
## Reviewed examples (filename → values)
{examples}
"""


# --------------------------------------------------------------------------- #
# Command
# --------------------------------------------------------------------------- #

def add_arguments(parser):
    parser.add_argument("file_id", nargs="?", help="row to write an answer for (with --set)")
    parser.add_argument("--set", nargs="+", metavar="COLUMN=VALUE", dest="assignments",
                        help=f"values for: {', '.join(SETTABLE)}")
    parser.add_argument("--note", help="one line for the reviewer; replaces Claude's "
                                       "earlier note in Notes")
    parser.add_argument("--list", type=int, metavar="N",
                        help="print the next N new rows as JSON (takes a backup)")
    parser.add_argument("--state", choices=IDENTIFIABLE_STATES + ("processed", "corrected"),
                        help="with --list: list rows in this state (default new); guessed "
                             "rows are identified again, and later rows (parked) become "
                             "guessed when identified. Either way take the whole list once "
                             "rather than the next N each batch. With --prepare: "
                             "only rows in this state (default processed, corrected and guessed)")
    parser.add_argument("--only", help="with --list: only rows whose RawPath contains this")
    parser.add_argument("--exclude", metavar="S",
                        help="with --list: leave out rows whose filename contains this "
                             "(case ignored)")
    parser.add_argument("--no-duplicates", action="store_true",
                        help="with --list: leave out rows with a suspected duplicate "
                             "(DuplicateOf)")
    parser.add_argument("--product-type", choices=pl.PRODUCT_TYPES,
                        help="with --list: only rows whose (identified) headline product is "
                             "of this type")
    parser.add_argument("--brief", action="store_true",
                        help="print the instructions for the identifying agents")
    parser.add_argument("--answers", metavar="FILE",
                        help='write many answers in one save: a JSON list of '
                             '{"FileID", "set": {column: value}, "note"}')
    parser.add_argument("--text", action="store_true",
                        help="with --answers: answers that set only TitleOverride and "
                             "DescriptionOverride, on a row in any state but set aside or "
                             "withdrawn. A row on the Internet Archive becomes corrected "
                             "(process sends the change); an unpublished row keeps its "
                             "filename (pinned in NewFilename)")
    parser.add_argument("--rename", action="store_true",
                        help="with --answers --text: an unpublished row's file takes its new "
                             "title's name instead of keeping its own")
    parser.add_argument("--prepare", metavar="DIR",
                        help="with --text: prepare a run of title and description rewriting "
                             "in DIR (text_work.py). --list N, --ids FILE, --only, --state and "
                             "--doc-type pick the rows")
    parser.add_argument("--verdicts", action="store_true",
                        help="with --prepare DIR: the second pass, once DIR's verdicts-*.json "
                             "judge its covers: the factory formula for each yes, Source = "
                             "third-party for each no, and batches for every no and unsure")
    parser.add_argument("--ids", metavar="FILE",
                        help="with --prepare: only these rows (a JSON list of FileIDs)")
    parser.add_argument("--doc-type", help="with --prepare: only rows of this DocType")
    parser.add_argument("--per-batch", type=int, default=25,
                        help="with --prepare: rows per agent batch (default 25)")
    parser.add_argument("--include-written", action="store_true",
                        help="with --prepare: also rows that already have a written "
                             "description (DescriptionOverride of 12 words or more)")
    parser.add_argument("--dry-run", action="store_true",
                        help="with --answers --text: print the changes as Markdown for "
                             "review and write nothing")
    parser.add_argument("--quick", action="store_true",
                        help="filename only (/quick-identify): --list gives names and skips "
                             "rows already answered so, --brief says not to open the PDFs, "
                             "and --set/--answers touch new rows only and leave them new")


    parser.add_argument("--products", action="store_true",
                        help="work on product records, not rows (/identify-products): --list N "
                             "gives the next products missing a style, film, mount, focal length "
                             "or aperture nobody has looked up (narrowed by --product-type and by "
                             "--only, part of an id), --brief the instructions, and --answers FILE "
                             "[--dry-run] writes them to data/products/")
    parser.add_argument("--unsure", action="store_true",
                        help="with --products --list: the products looked up before and left "
                             "unsure, instead")


def product_command(args) -> int:
    """identify --products: its own module, which works on records."""
    import product_details
    others = {"FILEID": args.file_id, "--set": args.assignments, "--note": args.note,
              "--state": args.state, "--exclude": args.exclude, "--quick": args.quick,
              "--no-duplicates": args.no_duplicates, "--text": args.text,
              "--rename": args.rename, "--prepare": args.prepare}
    wrong = [flag for flag, value in others.items() if value]
    if wrong:
        raise IdentifyError(f"{', '.join(wrong)} can't go with --products")
    if args.unsure and args.list is None:
        raise IdentifyError("--unsure goes with --products --list N")
    try:
        return product_details.run(args)
    except product_details.DetailsError as e:
        raise IdentifyError(str(e))


def prepare_text(args) -> int:
    """identify --text --prepare DIR: write a run of title and description work."""
    import text_work
    if not args.text:
        raise IdentifyError("--prepare goes with --text")
    if args.verdicts:
        try:
            counts = text_work.finish(pl.load_library(), args.prepare, args.per_batch)
        except (OSError, ValueError, KeyError) as e:
            raise IdentifyError(f"--verdicts: {e}")
        print(f"identify: {counts['yes']} official (factory-answers.json), {counts['no']} "
              f"third-party (source-answers.json), {counts['unsure']} unsure, "
              f"{counts['unchecked']} without a verdict; {counts['batches']} more batches")
        return 0
    ids = None
    if args.ids:
        with open(args.ids, encoding="utf-8") as f:
            ids = json.load(f)
    rows = pl.load_library()
    todo = text_work.text_rows(rows, args.list, args.state, args.only, args.doc_type, ids,
                               args.include_written)
    if not todo:
        print("identify: no rows to prepare")
        return 0
    counts = text_work.prepare(todo, rows, args.prepare, args.per_batch)
    print(f"identify: prepared {counts['rows']} rows in {args.prepare}: "
          f"{counts['factory']} that may be their maker's own ({counts['cover_grids']} cover grids), "
          f"{counts['agent_rows']} for agents in {counts['batches']} batches "
          f"({counts['with_text']} with text, {counts['sheets']} contact sheets)")
    return 0


def run(args) -> int:
    try:
        if args.products:
            return product_command(args)
        if args.unsure:
            raise IdentifyError("--unsure goes with --products --list N")
        if args.brief:
            print(build_brief(pl.load_library(), quick=args.quick))
            return 0
        if args.prepare:
            return prepare_text(args)
        state = args.state or "new"
        if args.state in ("processed", "corrected"):
            raise IdentifyError("--state processed/corrected only goes with --prepare")
        if args.list is not None:
            if args.quick and state != "new":
                raise IdentifyError("--quick only answers new rows")
            rows = pl.load_library()
            todo = rows_to_identify(rows, args.list, args.only, args.product_type, args.quick,
                                    args.exclude, args.no_duplicates, state)
            if todo:
                pl.backup_library("pre-quick-identify" if args.quick else "pre-identify")
            item = quick_work_item if args.quick else work_item
            print(json.dumps([item(r) for r in todo], indent=1, ensure_ascii=False))
            return 0
        if args.answers and args.text:
            answers = read_answers(args.answers, TEXT_COLUMNS)
            done, skipped = set_text_answers(answers, dry_run=args.dry_run, rename=args.rename)
            if args.dry_run:
                print(text_review(done))
            for file_id, reason in skipped.items():
                print(f"identify: skipped {file_id}: {reason}")
            verb = "would write" if args.dry_run else "wrote"
            print(f"identify: {verb} {len(done)}, {len(skipped)} skipped")
            return 0
        if args.text or args.dry_run or args.rename:
            raise IdentifyError("--text, --dry-run and --rename go with --answers FILE "
                                "(or --text with --prepare DIR)")
        if args.answers:
            answers = read_answers(args.answers)
            for file_id, values, _ in answers:
                for warning in vocabulary_warnings(values):
                    print(f"identify: warning: {file_id}: {warning}")
            saved, skipped = set_answers(answers, quick=args.quick)
            for file_id, reason in skipped.items():
                print(f"identify: skipped {file_id}: {reason}")
            print(f"identify: {len(saved)} saved, {len(skipped)} skipped")
            return 0
        if args.file_id and (args.assignments or args.note is not None):
            values = parse_assignments(args.assignments)
            for warning in vocabulary_warnings(values):
                print(f"identify: warning: {warning}")
            changes = set_answer(args.file_id, values, args.note, quick=args.quick)
            print(f"identify: {args.file_id} saved")
            for col, (old, new) in changes.items():
                print(f"  {col}: {old!r} -> {new!r}")
            return 0
    except IdentifyError as e:
        print(f"identify: {e}")
        return 1
    print("identify: give --list N, --brief, --answers FILE, or FILEID --set COLUMN=VALUE …")
    return 1
