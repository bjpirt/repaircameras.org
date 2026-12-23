"""
text_work.py — preparing the work for rewriting titles and descriptions
(`identify --text --prepare DIR`).

The agents that write a row's title and description cost most when they open its
PDF a page at a time, each call re-reading everything before it. So the work is
prepared here, once, by script, and each agent reads one batch file:

  * a row's own values, its products' names, /identify's note about it, and
    whether another row in the run has the same title;
  * the text of its cover, its contents page and a few pages through it, when the
    PDF has a text layer;
  * when it hasn't, one contact sheet: the cover and five pages, tiled into one
    small image.

A document the library files as the maker's own (an official type: a service or
repair manual, parts list, exploded diagram, service bulletin, adjustment guide or
wiring diagram, with the maker as its author) needs no agent to write when it
really is: its description is the factory formula (factory_description). The
library only assumes it is, so a run goes in two passes:

  1. `prepare`: those documents' covers are tiled into grids, a dozen and a half
     to an image, with any cover text alongside, for an agent to answer yes, no
     or unsure for each. Every other row goes into the agents' batch files.
  2. `finish` (after the verdicts are in): a yes gets the formula, written
     straight into an answers file; a no is marked Source = third-party, and a
     no or unsure goes into batch files to be described like the rest.
"""

import json
import os
import re
import subprocess

import process_library as pl

# The states whose text is rewritten: published, or identified and waiting for review
TEXT_STATES = ("processed", "corrected", "guessed")
# Issues and lessons keep their series' wording
SKIPPED_DOC_TYPES = ("issue", "lesson")
# Covers per grid in the first pass
PER_GRID = 16
# How much of a cover's text goes beside its grid
COVER_TEXT_CHARS = 300
VERDICTS = ("yes", "no", "unsure")
# A description at least this long was written for the row, not derived
WRITTEN_WORDS = 12
# More covered models than this are summed up as "and N other models"
MAX_COVERED = 8

LANGUAGES = ("English", "German", "French", "Italian", "Spanish", "Japanese", "Dutch",
             "Russian", "Portuguese", "Swedish", "Danish", "Czech", "Polish", "Chinese")
_CONTENTS = re.compile(r"\b(contents|table of|inhalt|sommaire|indice|index|目次)\b", re.I)

# How much text to keep from each part of a PDF
COVER_CHARS = 1500
CONTENTS_CHARS = 1500
SAMPLE_CHARS = 400
# A PDF has a usable text layer when its first pages hold this many words, mostly letters
MIN_WORDS = 150
MIN_LETTERS = 0.6


# --------------------------------------------------------------------------- #
# Which rows
# --------------------------------------------------------------------------- #

def has_written_description(row: dict) -> bool:
    return len((row.get("DescriptionOverride") or "").split()) >= WRITTEN_WORDS


def text_rows(rows, limit: int = None, state: str = None, only: str = None,
              doc_type: str = None, ids=None, include_written: bool = False) -> list:
    """The rows whose title and description are to be rewritten, in RawPath order:
    published or guessed, not an issue or lesson, and (unless `include_written`)
    not already given a written description. `ids` picks rows by FileID, for a
    pilot; the other filters still apply."""
    wanted = set(ids) if ids else None
    out = [r for r in rows
           if r.get("State") in ((state,) if state else TEXT_STATES)
           and r.get("DocType") not in SKIPPED_DOC_TYPES
           and (include_written or not has_written_description(r))
           and (wanted is None or r["FileID"] in wanted)
           and (not only or only.lower() in (r.get("RawPath") or "").lower())
           and (not doc_type or r.get("DocType") == doc_type)]
    out.sort(key=lambda r: r.get("RawPath") or "")
    return out[:limit] if limit else out


# --------------------------------------------------------------------------- #
# The factory formula
# --------------------------------------------------------------------------- #

def title_languages(title: str) -> list:
    """The languages a title names in brackets: "… (German, English, French)"."""
    m = re.search(r"\(([^()]*)\)\s*$", title or "")
    if not m:
        return []
    parts = [p.strip() for p in re.split(r",|\band\b|/", m.group(1)) if p.strip()]
    return parts if parts and all(p in LANGUAGES for p in parts) else []


# What a product of each type is called after its model ("the F2 camera"), and in
# the plural; a type with none (accessories, darkroom, tools) names the model alone
TYPE_NOUNS = {
    "film-cameras": ("camera", "cameras"),
    "digital-cameras": ("camera", "cameras"),
    "cine-cameras": ("cine camera", "cine cameras"),
    "lenses": ("lens", "lenses"),
    "shutters": ("shutter", "shutters"),
    "flashes": ("flash", "flashes"),
    "meters": ("meter", "meters"),
    "projectors": ("projector", "projectors"),
}


def covered_products(row: dict) -> list:
    """(make, model, product type) of every product the row covers, the headline first."""
    from pipeline import site_records
    registry = site_records.default_registry()
    out = []
    for e in site_records.parse_entries(row.get("Products")):
        if isinstance(e, tuple):
            out.append(tuple(e))
            continue
        names = registry.names(e)
        if names:
            out.append((names[0], names[1], str(registry.products[e].get("productType") or "")))
    return out


def _noun(model: str, ptype: str):
    """The (singular, plural) a model is named with, or None when its type has none
    or its name already says it ("Synchro Compur Shutter")."""
    nouns = TYPE_NOUNS.get(ptype)
    if not nouns:
        return None
    last = model.lower().split()[-1:] or [""]
    return None if last[0] in (nouns[0].split()[-1], nouns[1].split()[-1]) else nouns


def covered_phrase(row: dict) -> str:
    """What the row covers, each model named for what it is: "F2 and F2AS cameras",
    "20mm f/2.8 lens", "F2 camera and the DE-1 finder"; models of another make
    than the headline's keep their make. Blank when it covers nothing."""
    products = covered_products(row)
    if not products:
        return ""
    make = products[0][0]
    groups = {}                     # (singular, plural) or None -> names, in order
    for p_make, model, ptype in products:
        name = model if p_make == make else f"{p_make} {model}"
        groups.setdefault(_noun(model, ptype), []).append(name)
    if len(products) > MAX_COVERED:
        shown = MAX_COVERED - 1
        names = [n for ns in groups.values() for n in ns]
        (only,) = groups if len(groups) == 1 else (None,)
        others = only[1] if only else "models"
        return pl.join_and(names[:shown] + [f"{len(names) - shown} other {others}"])
    parts = []
    for nouns, names in groups.items():
        text = pl.join_and(names)
        if nouns:
            text += " " + (nouns[1] if len(names) > 1 else nouns[0])
        parts.append(text if not parts else f"the {text}")
    return pl.join_and(parts)


def is_factory_manual(row: dict) -> bool:
    """A document the library has as the maker's own: an official type (filed as
    a manual; not a course lesson), or a repair guide, whose author is its headline
    product's make, with no other author written over it and not marked
    third-party. A repair guide's author is never assumed, so its maker is only
    ever one that was written in."""
    official = pl.row_category(row) == "manuals" or row.get("DocType") == "repair-guide"
    if not official or row.get("DocType") == "lesson":
        return False
    if (row.get("Source") or "").strip() == "third-party":
        return False
    make = pl.row_product(row)[0]
    return bool(make) and _author(row) == make


def _author(row: dict) -> str:
    """The author the row shows: derived while it still is, else the one stored (a
    published guide's may have been written in when it was filed)."""
    if row.get("State") in pl.DERIVED_STATES:
        return pl.build_author(row)
    return pl.override(row, "Author") or row.get("Author") or pl.build_author(row)


def factory_description(row: dict) -> str:
    """"The original factory service manual from Nikon covering the F2 and F2AS cameras",
    in its languages when they aren't just English. Blank for any other row."""
    if not is_factory_manual(row):
        return ""
    make = pl.row_product(row)[0]
    kind = pl.doctype_display(row["DocType"]).lower()
    out = f"The original factory {kind} from {make}"
    covered = covered_phrase(row)
    if covered:
        out += f" covering the {covered}"
    languages = title_languages(row.get("Title"))
    if languages and languages != ["English"]:
        out += f", in {pl.join_and(languages)}"
    return out + "."


# --------------------------------------------------------------------------- #
# Reading a PDF cheaply
# --------------------------------------------------------------------------- #

def pdf_path(row: dict) -> str:
    """The PDF to read: the raw file, or the processed copy when that's all there is."""
    raw = os.path.join(pl.INCOMING, row.get("RawPath") or "")
    if row.get("RawPath") and os.path.exists(raw):
        return raw
    out = row.get("OutputPath") or ""
    processed = out if os.path.isabs(out) else os.path.join(pl.REPO_ROOT, out)
    return processed if out and os.path.exists(processed) else ""


def page_count(row: dict) -> int:
    try:
        return int(row.get("Pages") or 0)
    except ValueError:
        return 0


def page_text(path: str, first: int, last: int = None) -> str:
    try:
        out = subprocess.run(["pdftotext", "-f", str(first), "-l", str(last or first),
                              path, "-"], capture_output=True, text=True, timeout=60,
                             errors="replace").stdout
    except (OSError, subprocess.SubprocessError):
        return ""
    return re.sub(r"\s+", " ", out).strip()


def usable_text(text: str) -> bool:
    words = text.split()
    if len(words) < MIN_WORDS:
        return False
    letters = sum(c.isalpha() for c in text)
    return letters / max(1, len(text.replace(" ", ""))) >= MIN_LETTERS


def sample_pages(pages: int, n: int = 3) -> list:
    """Pages spread through the document, after its first two."""
    if pages <= 2:
        return []
    picks = {max(3, round(pages * (i + 1) / (n + 1))) for i in range(n)}
    return sorted(p for p in picks if p <= pages)


def excerpt(path: str, pages: int) -> dict:
    """The cover's text, the contents page's and a few samples; empty when the
    PDF has no usable text layer."""
    head = page_text(path, 1, min(4, pages or 4))
    if not usable_text(head):
        return {}
    out = {"cover": page_text(path, 1, min(2, pages or 2))[:COVER_CHARS]}
    for p in range(2, min(10, pages or 10) + 1):
        text = page_text(path, p)
        if _CONTENTS.search(text[:300]):
            out["contents"] = {"page": p, "text": text[:CONTENTS_CHARS]}
            break
    out["samples"] = [{"page": p, "text": page_text(path, p)[:SAMPLE_CHARS]}
                      for p in sample_pages(pages)]
    return out


def render(path: str, page: int, out_png: str, longest: int) -> bool:
    """Render one page with its longest side `longest` pixels, so an outsized page
    (a fold-out drawing) doesn't swell its grid and shrink every other tile."""
    stem = out_png[:-4]
    try:
        subprocess.run(["pdftoppm", "-scale-to", str(longest), "-png", "-singlefile",
                        "-f", str(page), "-l", str(page), path, stem],
                       capture_output=True, timeout=120, check=True)
    except (OSError, subprocess.SubprocessError):
        return False
    return os.path.exists(out_png)


def montage(images: list, out_png: str, tile: str, labels: list = None) -> bool:
    """Tile images into one (ImageMagick), each under its label when given."""
    if not images:
        return False
    cmd = ["montage"]
    for i, img in enumerate(images):
        if labels:
            cmd += ["-label", labels[i]]
        cmd.append(img)
    cmd += ["-tile", tile, "-geometry", "+6+6", "-pointsize", "11", out_png]
    try:
        subprocess.run(cmd, capture_output=True, timeout=300, check=True)
    except (OSError, subprocess.SubprocessError):
        return False
    return os.path.exists(out_png)


def contact_sheet(path: str, pages: int, out_png: str, tmp_dir: str) -> bool:
    """The cover and up to five pages through the document, as one small image."""
    picks = [1] + sample_pages(pages, 5)
    images = []
    for p in picks:
        png = os.path.join(tmp_dir, f"p{p}.png")
        if render(path, p, png, longest=500):
            images.append(png)
    return montage(images, out_png, tile="3x")


# --------------------------------------------------------------------------- #
# Preparing a run
# --------------------------------------------------------------------------- #

def product_names(value: str) -> list:
    from pipeline import site_records
    registry = site_records.default_registry()
    out = []
    for e in site_records.parse_entries(value):
        names = e[:2] if isinstance(e, tuple) else registry.names(e)
        out.append(" ".join(names) if names else str(e))
    return out


def shared_titles(rows) -> set:
    """Titles held by more than one row of the library (outside duplicates)."""
    seen = {}
    for r in rows:
        if r.get("State") in TEXT_STATES:
            seen[r.get("Title")] = seen.get(r.get("Title"), 0) + 1
    return {t for t, n in seen.items() if n > 1 and t}


def batch_item(row: dict, shared: set, sheet_dir: str) -> dict:
    """What an agent needs to write one row's title and description."""
    from identify import claude_note
    path = pdf_path(row)
    pages = page_count(row)
    item = {
        "FileID": row["FileID"],
        "State": row.get("State"),
        "DocType": row.get("DocType"),
        "Pages": pages,
        "Filename": os.path.basename(row.get("RawPath") or ""),
        "Title": row.get("Title"),
        "TitleShared": row.get("Title") in shared,
        "Description": row.get("Description"),
        "Author": row.get("Author"),
        "Products": product_names(row.get("Products")),
        "RelatedProducts": product_names(row.get("RelatedProducts")),
        "IdentifyNote": claude_note(row.get("Notes")),
    }
    if not path:
        item["Missing"] = True
        return item
    text = excerpt(path, pages)
    if text:
        item["Text"] = text
    else:
        sheet = os.path.join(sheet_dir, f"{row['FileID']}.png")
        tmp = os.path.join(sheet_dir, f".{row['FileID']}")
        os.makedirs(tmp, exist_ok=True)
        if contact_sheet(path, pages, sheet, tmp):
            item["Sheet"] = sheet
        for f in os.listdir(tmp):
            os.remove(os.path.join(tmp, f))
        os.rmdir(tmp)
    return item


def cover_grid(rows, out_png: str, tmp_dir: str) -> list:
    """The rows' covers in one image, each labelled with its FileID. Returns the
    FileIDs that made it in."""
    images, labels, done = [], [], []
    for r in rows:
        path = pdf_path(r)
        png = os.path.join(tmp_dir, f"{r['FileID']}.png")
        if path and render(path, 1, png, longest=330):
            images.append(png)
            labels.append(r["FileID"])
            done.append(r["FileID"])
    montage(images, out_png, tile="4x", labels=labels)
    for f in images:
        os.remove(f)
    return done


def write_json(path: str, data) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)


def cover_text(row: dict) -> str:
    """The start of the cover's text, when the PDF has a text layer."""
    path = pdf_path(row)
    text = page_text(path, 1) if path else ""
    return text[:COVER_TEXT_CHARS] if usable_text(page_text(path, 1, 2) if path else "") else ""


def write_batches(rows, shared: set, out_dir: str, per_batch: int, first: int = 1,
                  extra=None, progress=print) -> dict:
    """batch-NN.json files of agent work, numbered from `first`. `extra` adds
    fields to a row's item (FileID -> dict)."""
    sheet_dir = os.path.join(out_dir, "sheets")
    os.makedirs(sheet_dir, exist_ok=True)
    with_text = sheets = batches = 0
    for i in range(0, len(rows), per_batch):
        n = first + i // per_batch
        items = []
        for r in rows[i:i + per_batch]:
            item = batch_item(r, shared, sheet_dir)
            item.update((extra or {}).get(r["FileID"], {}))
            with_text += "Text" in item
            sheets += "Sheet" in item
            items.append(item)
        write_json(os.path.join(out_dir, f"batch-{n:02d}.json"), items)
        batches += 1
        progress(f"text: batch {n}: {len(items)} rows")
    return {"batches": batches, "with_text": with_text, "sheets": sheets}


def prepare(rows, all_rows, out_dir: str, per_batch: int = 25, per_grid: int = PER_GRID,
            progress=print) -> dict:
    """The first pass. Into out_dir: covers-NN.png and .json, the covers of the
    rows that may be their maker's own, for an agent to judge; batch-NN.json
    (with sheets/ for PDFs without text) for every other row. Returns counts."""
    os.makedirs(out_dir, exist_ok=True)
    shared = shared_titles(all_rows)
    factory = [r for r in rows if is_factory_manual(r)]
    others = [r for r in rows if not is_factory_manual(r)]

    grids = 0
    for i in range(0, len(factory), per_grid):
        chunk = factory[i:i + per_grid]
        n = i // per_grid + 1
        tmp = os.path.join(out_dir, f".covers-{n:02d}")
        os.makedirs(tmp, exist_ok=True)
        ids = cover_grid(chunk, os.path.join(out_dir, f"covers-{n:02d}.png"), tmp)
        os.rmdir(tmp)
        listing = []
        for r in chunk:
            entry = {"FileID": r["FileID"], "Title": r.get("Title"), "DocType": r.get("DocType"),
                     "Pages": page_count(r), "Filename": os.path.basename(r.get("RawPath") or ""),
                     "OnGrid": r["FileID"] in ids}
            text = cover_text(r)
            if text:
                entry["CoverText"] = text
            listing.append(entry)
        write_json(os.path.join(out_dir, f"covers-{n:02d}.json"), listing)
        grids += 1
        progress(f"text: covers {n}: {len(ids)} of {len(chunk)}")

    counts = write_batches(others, shared, out_dir, per_batch, progress=progress)
    return {"rows": len(rows), "factory": len(factory), "cover_grids": grids,
            "agent_rows": len(others), **counts}


def read_verdicts(out_dir: str) -> dict:
    """FileID -> {"official": yes/no/unsure, "note"} from out_dir's verdicts-*.json."""
    out = {}
    for name in sorted(os.listdir(out_dir)):
        if name.startswith("verdicts-") and name.endswith(".json"):
            with open(os.path.join(out_dir, name), encoding="utf-8") as f:
                for v in json.load(f):
                    official = str(v.get("official", "")).strip().lower()
                    if official not in VERDICTS:
                        raise ValueError(f"{name}: {v.get('FileID')}: official must be "
                                         f"one of {', '.join(VERDICTS)}, not {official!r}")
                    out[v["FileID"]] = {"official": official, "note": v.get("note") or ""}
    return out


def finish(all_rows, out_dir: str, per_batch: int = 25, progress=print) -> dict:
    """The second pass, once the covers have their verdicts. Writes
    factory-answers.json (the formula, for each yes), source-answers.json
    (Source = third-party, for each no) and more batch-NN.json files (every no
    and unsure, with its verdict, to be described like the rest). A cover
    without a verdict is left for the next run."""
    by_id = {r["FileID"]: r for r in all_rows}
    shared = shared_titles(all_rows)
    listed = []
    for name in sorted(os.listdir(out_dir)):
        if name.startswith("covers-") and name.endswith(".json"):
            with open(os.path.join(out_dir, name), encoding="utf-8") as f:
                listed += [e["FileID"] for e in json.load(f)]
    verdicts = read_verdicts(out_dir)
    yes = [by_id[i] for i in listed if verdicts.get(i, {}).get("official") == "yes"]
    no = [by_id[i] for i in listed if verdicts.get(i, {}).get("official") == "no"]
    unsure = [by_id[i] for i in listed if verdicts.get(i, {}).get("official") == "unsure"]

    write_json(os.path.join(out_dir, "factory-answers.json"),
               [{"FileID": r["FileID"], "set": {"DescriptionOverride": factory_description(r)},
                 "note": "factory formula"} for r in yes if factory_description(r)])
    write_json(os.path.join(out_dir, "source-answers.json"),
               [{"FileID": r["FileID"], "set": {"Source": "third-party"},
                 "note": verdicts[r["FileID"]]["note"] or "not the maker's own"} for r in no])

    first = 1 + sum(1 for n in os.listdir(out_dir) if n.startswith("batch-") and n.endswith(".json"))
    recheck = sorted(no + unsure, key=lambda r: r.get("RawPath") or "")
    extra = {r["FileID"]: {"CoverCheck": verdicts[r["FileID"]]} for r in recheck}
    counts = write_batches(recheck, shared, out_dir, per_batch, first, extra, progress)
    return {"yes": len(yes), "no": len(no), "unsure": len(unsure),
            "unchecked": len(listed) - len(yes) - len(no) - len(unsure), **counts}
