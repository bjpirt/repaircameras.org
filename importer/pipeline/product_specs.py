"""
What a product is beyond its type: the five optional fields of its record.

  styles, film, mounts   lists of slugs from taxonomy/styles.json, film.json, mounts.json
  focalLength            a lens's, {min, max} in mm; the same number twice for a prime
  maxAperture            a lens's widest f-number

Which of them a product can have depends on its type. The rules are a port of
lib/productSpecs.ts, which fails the site's build on a record that breaks them: keep
the two the same (tests/test_product_specs.py checks every record against these).

Specs are a dict holding only the fields a product has. `form` and `parse` turn them
into what the library app shows and back: a focal length is typed "50" or "70-210".
A record's `specsChecked` says why specs that were looked up are still blank, as
{field: "none: …"} (it has none) or {field: "unsure: …"} (couldn't be settled); a camera
with no mount just says "fixed" (its lens is) or "board" (its lenses go on boards).
`identify --products` (product_details.py) writes these and passes over what has one.
This module knows nothing about files; site_records.py reads and writes the records.
"""

import re

import vocabularies

LISTS = ("styles", "film", "mounts")
FIELDS = (*LISTS, "focalLength", "maxAperture")
CHECKED = "specsChecked"
# The one-word notes on a camera with no lens mount
NO_MOUNT = ("fixed", "board")
# The types whose products can have a lens mount
MOUNT_TYPES = ("lenses", "film-cameras", "digital-cameras", "cine-cameras")
_NUMBER = r"(\d*\.?\d+)"


def choices(ptype: str) -> dict:
    """{field: {slug: label}} for the styles, film and mounts a type can have."""
    styles = next((t["styles"] for t in vocabularies.STYLES if t["productType"] == ptype), [])
    film = [f for f in vocabularies.FILM if ptype in f["productTypes"]]
    mounts = vocabularies.MOUNTS if ptype in MOUNT_TYPES else []
    return {field: {e["slug"]: e["label"] for e in entries}
            for field, entries in zip(LISTS, (styles, film, mounts))}


def is_lens(ptype: str) -> bool:
    return ptype == "lenses"


def fields(ptype: str) -> list:
    """The specs a type can have, in the order records hold them."""
    allowed = choices(ptype)
    return [f for f in LISTS if allowed[f]] + (["focalLength", "maxAperture"]
                                               if is_lens(ptype) else [])


def note(field: str, text: str) -> str:
    """A note on a blank spec, tidied: one line, and no double quotes, which the site's
    YAML would quote differently. Raises ValueError unless it's "none: …" or "unsure: …",
    or for mounts, one of NO_MOUNT."""
    tidy = " ".join(str(text or "").split()).replace('"', "'")
    if field == "mounts" and tidy in NO_MOUNT:
        return tidy
    if not re.match(r"(none|unsure): \S", tidy):
        words = "'fixed', 'board', or " if field == "mounts" else ""
        raise ValueError(f"{field}: {tidy!r} should be {words}'none: ' or 'unsure: ' "
                         "and the reason")
    return tidy


def read_checked(record: dict) -> dict:
    """The notes on blank specs in a record's frontmatter."""
    return dict(record.get(CHECKED) or {})


def still_blank(checked: dict, specs: dict) -> dict:
    """The notes less those on specs the product now has."""
    return {f: checked[f] for f in FIELDS if f in checked and f not in specs}


def _number(text):
    """A number as YAML and people write it: 50, not 50.0."""
    value = float(text)
    return int(value) if value.is_integer() else value


def read(record: dict) -> dict:
    """The specs in a record's frontmatter (site_records.frontmatter, all strings)."""
    specs = {field: list(record[field]) for field in LISTS if record.get(field)}
    focal = record.get("focalLength")
    if focal:
        specs["focalLength"] = {"min": _number(focal["min"]), "max": _number(focal["max"])}
    if record.get("maxAperture"):
        specs["maxAperture"] = _number(record["maxAperture"])
    return specs


def focal_text(focal: dict) -> str:
    return f"{focal['min']}" if focal["min"] == focal["max"] else f"{focal['min']}-{focal['max']}"


def form(specs: dict) -> dict:
    """Specs as the app's fields hold them: every field, the numbers as text."""
    return {**{field: list(specs.get(field, [])) for field in LISTS},
            "focalLength": focal_text(specs["focalLength"]) if "focalLength" in specs else "",
            "maxAperture": str(specs.get("maxAperture", ""))}


def parse(ptype: str, fields: dict) -> dict:
    """The specs typed for a product of a type. Raises ValueError saying what's wrong."""
    specs, problems, allowed = {}, [], choices(ptype)
    for field in LISTS:
        values = list(dict.fromkeys(str(v) for v in fields.get(field) or []))
        problems += [f"{field}: {v} isn't one for {ptype}" for v in values
                     if v not in allowed[field]]
        if values:
            specs[field] = values
    focal = str(fields.get("focalLength") or "").strip()
    aperture = str(fields.get("maxAperture") or "").strip()
    if (focal or aperture) and not is_lens(ptype):
        problems.append("only lenses have a focal length and aperture")
    if focal:
        m = re.fullmatch(rf"{_NUMBER}(?:\s*[-–]\s*{_NUMBER})?\s*(?:mm)?", focal)
        low, high = (_number(m[1]), _number(m[2] or m[1])) if m else (0, 0)
        if not 0 < low <= high:
            problems.append(f"focal length {focal!r} should be in mm, like 50, or 70-210 for a zoom")
        specs["focalLength"] = {"min": low, "max": high}
    if aperture:
        m = re.fullmatch(rf"(?:f/?)?\s*{_NUMBER}", aperture, re.I)
        value = _number(m[1]) if m else 0
        if not value > 0:
            problems.append(f"aperture {aperture!r} should be the widest f-number, like 2.8")
        specs["maxAperture"] = value
    if problems:
        raise ValueError("; ".join(problems))
    return specs


def fit(ptype: str, specs: dict) -> tuple:
    """(the specs a type can have, labels of those it can't), for a product that's
    becoming another type."""
    allowed, kept, removed = choices(ptype), {}, []
    labels = {field: {} for field in LISTS}
    for t in vocabularies.STYLES:
        labels["styles"].update({s["slug"]: s["label"] for s in t["styles"]})
    labels["film"] = {f["slug"]: f["label"] for f in vocabularies.FILM}
    labels["mounts"] = {m["slug"]: m["label"] for m in vocabularies.MOUNTS}
    for field in LISTS:
        values = specs.get(field, [])
        if fitting := [v for v in values if v in allowed[field]]:
            kept[field] = fitting
        removed += [labels[field].get(v, v) for v in values if v not in allowed[field]]
    for field, label in (("focalLength", "focal length"), ("maxAperture", "aperture")):
        if field in specs:
            if is_lens(ptype):
                kept[field] = specs[field]
            else:
                removed.append(label)
    return kept, removed


def summary(ptype: str, specs: dict) -> str:
    """One line for the app: "Zoom · Nikon F · 70-210mm · f/4"."""
    allowed = choices(ptype)
    parts = [allowed[field].get(v, v) for field in LISTS for v in specs.get(field, [])]
    if "focalLength" in specs:
        parts.append(f"{focal_text(specs['focalLength'])}mm")
    if "maxAperture" in specs:
        parts.append(f"f/{specs['maxAperture']}")
    return " · ".join(parts)


def vocabulary(ptypes) -> dict:
    """What the app's form offers for each type: {type: {styles: [[slug, label]…],
    film, mounts, lens}}."""
    return {t: {**{field: [list(pair) for pair in options.items()]
                   for field, options in choices(t).items()},
                "lens": is_lens(t)} for t in ptypes}
