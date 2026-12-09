"""
The repaircameras.org pages that `process` (its link stage) links an archived document from.

The site has three sections of item pages, built from the same `item.11ty.tsx`
layout and told apart by directory and tag:

    site/cameras/<make>/<model>.md    tags: [cameras]
    site/lenses/<make>/<model>.md     tags: [lenses]
    site/shutters/<make>/<model>.md   tags: [shutters]

Each make directory also has an `index.md` for its manufacturer index page. The
lens and shutter ones say which collection to list (`itemCollection: lenses`) and
what to call it (`itemLabel: Lens`); the camera ones rely on the layout's defaults.
The shutters section is new: the site needs its own top-level index and nav link
for it, which is site code rather than anything this writes.

A document is linked from a page by naming its stem in the page's
`relatedArchives:` list. Which pages (plan_page_links):

  * its headline item, Manufacturer + Model, in the section its ProductType
    says: `lenses` under site/lenses/, `shutters` under site/shutters/, every
    other type (flashes, meters, accessories…) under site/cameras/.
    This is the one target allowed to *create* a page (and the make's index).
  * every (Make, Model) in CamerasCovered — in whichever section already has a
    page for it. These are prose and don't reliably slug to a filename, so a
    missing one is reported rather than created next to the real page.

Older lens pages live under site/cameras/ (site/cameras/canon/e-f.md is a lens).
A lens whose page is already there is linked there, not given a second page.

Pages are edited as lines, never parsed and re-dumped: they're hand-written, and a
YAML round-trip would reorder keys and reformat values on every page touched.
"""

import os
from dataclasses import dataclass

import process_library as pl
import vocabularies


@dataclass(frozen=True)
class Section:
    name: str            # the directory under site/ and the page's tag
    item_label: str      # what the manufacturer index calls one item

    def subdir(self):
        return os.path.join("site", self.name)


CAMERAS = Section("cameras", "Camera")
LENSES = Section("lenses", "Lens")
SHUTTERS = Section("shutters", "Shutter")
SECTIONS = (CAMERAS, LENSES, SHUTTERS)

# Key order matches the existing pages exactly. The body is left empty — 213 of
# the 432 camera pages have none, so that's normal rather than a stub.
ITEM_PAGE_TEMPLATE = """---
layout: item.11ty.tsx
tags:
  - {section}
manufacturer: {make}
model: {model}
relatedFiles:
relatedLinks:
relatedArchives:
  - {stem}
---
"""

# Every make directory has one, or its manufacturer index page won't build. The
# camera ones carry no itemCollection: the layout defaults to cameras, and the 49
# existing indexes are written that way.
CAMERA_INDEX_TEMPLATE = """---
tags: manufacturers
layout: manufacturerIndex.11ty.tsx
manufacturer: {make}
---
"""
LENS_INDEX_TEMPLATE = """---
tags: manufacturers
layout: manufacturerIndex.11ty.tsx
manufacturer: {make}
itemCollection: lenses
itemLabel: Lens
---
"""
SHUTTER_INDEX_TEMPLATE = """---
tags: manufacturers
layout: manufacturerIndex.11ty.tsx
manufacturer: {make}
itemCollection: shutters
itemLabel: Shutter
---
"""
INDEX_TEMPLATES = {CAMERAS: CAMERA_INDEX_TEMPLATE, LENSES: LENS_INDEX_TEMPLATE,
                   SHUTTERS: SHUTTER_INDEX_TEMPLATE}
# Each ProductType's section, from taxonomy/product-types.json; anything else
# (an unknown or legacy value) is under cameras/.
_SECTION_NAMED = {section.name: section for section in SECTIONS}
SECTION_BY_TYPE = {p["slug"]: _SECTION_NAMED[p["section"]] for p in vocabularies.PRODUCT_TYPES}


# --------------------------------------------------------------------------- #
# Where pages are
# --------------------------------------------------------------------------- #

def section_for(row: dict) -> Section:
    return SECTION_BY_TYPE.get((row.get("ProductType") or "").strip(), CAMERAS)


def slug(section: Section, model: str) -> str:
    """A model's page filename, without .md.

    Cameras use norm() as-is, which reproduces the existing filenames exactly:
    "Retina IIIs" -> retina-iiis, "AE-1" -> ae-1. Lenses drop the "/" of an
    aperture first, so "SMC Takumar 50mm f/1.4" -> smc-takumar-50mm-f1-4 (as the
    site's first lens page is named) rather than …-f-1-4.
    """
    if section is LENSES:
        model = (model or "").replace("/", "")
    return pl.norm(model or "")


def page_path(repo_root: str, section: Section, make: str, model: str) -> str:
    """site/<section>/<make>/<model>.md, or "" if make/model can't name one."""
    make_slug, model_slug = pl.norm(make or ""), slug(section, model)
    if not make_slug or not model_slug:
        return ""
    return os.path.join(repo_root, section.subdir(), make_slug, model_slug + ".md")


def item_pages(repo_root: str):
    """Every item page in every section (manufacturer indexes included)."""
    for section in SECTIONS:
        for dirpath, _dirs, files in os.walk(os.path.join(repo_root, section.subdir())):
            for fn in sorted(files):
                if fn.endswith(".md"):
                    yield os.path.join(dirpath, fn)


def existing_page(repo_root: str, make: str, model: str, prefer: Section) -> str:
    """The page for make/model in any section, `prefer` first, or ""."""
    order = [prefer] + [s for s in SECTIONS if s is not prefer]
    for section in order:
        path = page_path(repo_root, section, make, model)
        if path and os.path.isfile(path):
            return path
    return ""


# --------------------------------------------------------------------------- #
# What a row is about
# --------------------------------------------------------------------------- #

def headline_item(row: dict):
    """The one page this document *is* about, as (make, model), or None.

    Model "Various" is excluded: it's the library's way of saying "several items,
    listed in CamerasCovered", so it names no page — and the headline is the only
    target allowed to create one, which would make `site/cameras/fuji/various.md`.
    """
    make = (row.get("Manufacturer") or "").strip()
    model = (row.get("Model") or "").strip()
    if not make or not model or model.lower() == "various":
        return None
    return (make, model)


def covered_items(row: dict):
    """Every (make, model) named in CamerasCovered."""
    return [(mk, md) for mk, md in pl.parse_cameras_covered(row.get("CamerasCovered", ""))
            if mk and md]


# --------------------------------------------------------------------------- #
# Planning the links
# --------------------------------------------------------------------------- #

def plan_page_links(repo_root: str, row: dict, stem: str):
    """Which pages should name this archived file.

    Returns (actions, notes, linked): actions are ("append"|"create", path, text)
    to write in order, notes are lines to print, and `linked` says whether the
    document ends up referenced from anywhere at all.
    """
    actions, notes = [], []
    section = section_for(row)
    targets, seen = [], set()

    head = headline_item(row)
    if head:
        path = existing_page(repo_root, *head, prefer=section) \
            or page_path(repo_root, section, *head)
        if path:
            seen.add(path)
            targets.append((head, True, path))
    for item in covered_items(row):
        path = existing_page(repo_root, *item, prefer=section) \
            or page_path(repo_root, section, *item)
        if path and path not in seen:
            seen.add(path)
            targets.append((item, False, path))

    linked = False
    for (make, model), is_head, path in targets:
        rel = os.path.relpath(path, repo_root)
        if os.path.isfile(path):
            text = open(path, encoding="utf-8").read()
            if page_lists_archive(text, stem):
                notes.append(f"· already linked from {rel}")
                linked = True
                continue
            new_text, changed = add_related_archive(text, stem)
            if changed:
                actions.append(("append", path, new_text))
                notes.append(f"~ {rel}  (+ relatedArchives: {stem})")
                linked = True
            else:
                notes.append(f"! {rel} has no relatedArchives list to add to — "
                             "add it by hand")
        elif is_head:
            idx = os.path.join(os.path.dirname(path), "index.md")
            if not os.path.isfile(idx):
                actions.append(("create", idx, INDEX_TEMPLATES[section].format(make=make)))
                notes.append(f"+ {os.path.relpath(idx, repo_root)}  (new {section.name} "
                             "manufacturer index)")
            actions.append(("create", path, ITEM_PAGE_TEMPLATE.format(
                section=section.name, make=make, model=model, stem=stem)))
            notes.append(f"+ {rel}  (new {section.item_label.lower()} page, "
                         f"relatedArchives: {stem})")
            linked = True
        else:
            notes.append(f"! {make} {model} is covered by this document but has no "
                         f"page at {rel} — add it by hand")

    if not linked:
        # Nothing we could name worked. It may still be referenced from a page we
        # didn't derive, so say so rather than reporting it as orphaned.
        elsewhere = next((pg for pg in item_pages(repo_root)
                          if page_lists_archive(open(pg, encoding="utf-8").read(), stem)),
                         None)
        if elsewhere:
            notes.append(f"· already linked from {os.path.relpath(elsewhere, repo_root)}")
            linked = True
        elif not targets:
            notes.append("! nothing links to it, and neither Manufacturer/Model nor "
                         "CamerasCovered can name a page — add it by hand")
    return actions, notes, linked


def write_actions(actions):
    """Carry out plan_page_links' actions."""
    for _kind, path, body in actions:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(body)


# --------------------------------------------------------------------------- #
# Editing a page's frontmatter, as lines
# --------------------------------------------------------------------------- #

def page_lists_archive(text: str, stem: str) -> bool:
    """True if this page's relatedArchives already names stem."""
    return any(line.strip() == f"- {stem}" for line in text.split("\n"))


def add_related_archive(text: str, stem: str):
    """Append `- stem` to a page's relatedArchives list. Returns (text, changed).

    Handles the empty `relatedArchives:` case (many pages carry the key with
    nothing under it) by inserting straight after it, and is idempotent.
    """
    lines = text.split("\n")
    if not lines or lines[0].strip() != "---":
        return text, False
    end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
    if end is None:
        return text, False
    key = next((i for i in range(1, end) if lines[i].startswith("relatedArchives:")), None)
    if key is None:
        return text, False
    j = key + 1
    while j < end and lines[j].startswith("  - "):
        if lines[j][4:].strip() == stem:
            return text, False          # already listed
        j += 1
    lines.insert(j, f"  - {stem}")
    return "\n".join(lines), True


def convert_page_reference(text: str, file_key: str, archive_key: str):
    """Move one reference from relatedFiles to relatedArchives.

    The rest of the frontmatter — key order, blank values like `relatedLinks:`,
    the prose body — comes back byte-identical. Returns (new_text, changed).
    """
    lines = text.split("\n")
    out, removed = [], False
    for line in lines:
        if line.strip() == f"- {file_key}":
            removed = True
            continue
        out.append(line)
    if not removed:
        return text, False

    entry = f"  - {archive_key}"
    if any(l.strip() == f"- {archive_key}" for l in out):
        return "\n".join(out), True          # already listed; the removal is enough

    for i, line in enumerate(out):
        if line.startswith("relatedArchives:"):
            out.insert(i + 1, entry)
            break
    else:
        # No relatedArchives key yet. Put it after relatedLinks when that exists
        # (matching the layout already in the repo), else before the closing ---.
        anchor = next((i for i, l in enumerate(out) if l.startswith("relatedLinks:")), None)
        if anchor is not None:
            end = anchor + 1
            while end < len(out) and out[end].startswith("  - "):
                end += 1
        else:
            end = next((i for i, l in enumerate(out) if i > 0 and l.strip() == "---"),
                       len(out))
        out[end:end] = ["relatedArchives:", entry]
    return "\n".join(out), True
