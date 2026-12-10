"""
The site's records in the repo's `data/`, as the importer reads and adds to them:

  data/makes/{make}.md            name, aliases
  data/products/{make}/{model}.md model, productType, aliases; its id is {make}/{model}
  data/series/{slug}.md           a periodical or course

The site builds its pages from these and from library.json's published rows
(lib/catalog.ts). A row's `Products` column lists the product ids it's listed
under, headline first; one naming a product with no record fails the site's
build, so linking refuses it (repo.link) and the consistency check reports it.

Working out a row's Products (`Registry.suggest`, which the app runs when a row
is confirmed) matches its Manufacturer + Model (the headline) and each
CamerasCovered pair against the records, folding names as the product
migration did (`name_key`: "AE-1" = "AE1", "Voigtländer" = "voigtlander"), over
each make's name and aliases and each product's model, aliases and id.

A headline with no record gets a new id (`slugify`, as lib/slug.ts), and the
record itself is written only when the row goes live (`create_headline`), so a
row set aside never leaves an empty product page behind. Covered names are prose
and don't slug reliably, so one with no record is only reported.

The records are markdown with YAML frontmatter. The importer reads only flat
scalars and lists of strings (no YAML dependency), and writes new records and
single lines the same way.
"""

import json
import os
import re
import unicodedata

import course_lessons
import process_library as pl
import vocabularies

PRODUCTS_DIR = os.path.join("data", "products")
MAKES_DIR = os.path.join("data", "makes")
SERIES_DIR = os.path.join("data", "series")
SEPARATOR = ","
JOIN = ", "
ID_PATTERN = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*/[a-z0-9]+(-[a-z0-9]+)*")


# --------------------------------------------------------------------------- #
# Names
# --------------------------------------------------------------------------- #

def _unaccented(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", text)
                   if not unicodedata.combining(c))


def name_key(name: str) -> str:
    """A name folded for matching: "Voigtländer" and "voigtlander", "AE-1" and
    "AE1" (lib/migration/migrate.ts nameKey)."""
    return re.sub(r"[^a-z0-9]", "", _unaccented(name or "").lower().replace("ß", "ss"))


def slugify(text: str) -> str:
    """A record's slug, as lib/slug.ts: "EF 24mm f/2.8" -> "ef-24mm-f2-8"."""
    text = _unaccented(text or "").lower().replace("/", "")
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")


def product_ids(row: dict) -> list:
    """The row's Products, headline first."""
    return [p.strip() for p in (row.get("Products") or "").split(SEPARATOR) if p.strip()]


def join_products(ids) -> str:
    return JOIN.join(dict.fromkeys(ids))


# --------------------------------------------------------------------------- #
# Reading and writing records
# --------------------------------------------------------------------------- #

def product_path(repo_root: str, product_id: str) -> str:
    return os.path.join(repo_root, PRODUCTS_DIR, f"{product_id}.md")


def make_path(repo_root: str, make_id: str) -> str:
    return os.path.join(repo_root, MAKES_DIR, f"{make_id}.md")


def missing_products(repo_root: str, row: dict) -> list:
    """The row's product ids that have no record."""
    return [p for p in product_ids(row) if not os.path.isfile(product_path(repo_root, p))]


def has_series(repo_root: str, slug: str) -> bool:
    return os.path.isfile(os.path.join(repo_root, SERIES_DIR, f"{slug}.md"))


def _unquote(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] == '"':
        try:
            return json.loads(value)
        except ValueError:
            return value[1:-1]
    if len(value) >= 2 and value[0] == value[-1] == "'":
        return value[1:-1].replace("''", "'")
    return value


def frontmatter(path: str) -> dict:
    """A record's frontmatter: flat scalars (unquoted, as strings) and lists of
    strings, in block (`- x`) or empty (`[]`) form. Anything nested is skipped."""
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    match = re.match(r"---\n(.*?)\n---", text, re.S)
    if not match:
        return {}
    fields, current = {}, None
    for line in match.group(1).splitlines():
        item = re.match(r"\s+-\s+(.+?)\s*$", line) or re.match(r"-\s+(.+?)\s*$", line)
        if item and current is not None:
            fields[current].append(_unquote(item.group(1)))
            continue
        m = re.match(r"([A-Za-z][\w-]*):\s*(.*?)\s*$", line)
        if not m:
            current = None
            continue
        key, value = m.groups()
        if value == "":
            fields[key], current = [], key
        else:
            fields[key], current = ([] if value == "[]" else _unquote(value)), None
    return fields


_PLAIN = re.compile(r"[A-Za-z0-9(][^\n]*")
_NOT_STRINGS = re.compile(r"(?i)(true|false|null|~|yes|no|on|off|[-+]?(\d[\d_]*(\.\d*)?|\.\d+)"
                          r"([eE][-+]?\d+)?|0x[0-9a-f]+|0o[0-7]+|[-+]?\.inf|\.nan)")


def yaml_scalar(value: str) -> str:
    """A string as YAML: plain where that reads back as the same string,
    else double-quoted (a JSON string is a valid YAML one)."""
    if (_PLAIN.fullmatch(value) and not _NOT_STRINGS.fullmatch(value)
            and value == value.strip() and ": " not in value and " #" not in value
            and not value.endswith(":")):
        return value
    return json.dumps(value, ensure_ascii=False)


def write_record(path: str, fields: dict):
    """A new record with no body, laid out as the site's stringifyFrontmatter
    lays them out. Empty lists are left out (the schemas default them)."""
    lines = []
    for key, value in fields.items():
        if isinstance(value, list):
            if value:
                lines.append(f"{key}:")
                lines += [f"  - {yaml_scalar(v)}" for v in value]
        else:
            lines.append(f"{key}: {yaml_scalar(value)}")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("---\n" + "\n".join(lines) + "\n---\n\n\n")


def set_field(path: str, key: str, value: str):
    """Replace one scalar line of a record's frontmatter, leaving the rest of the
    hand-written file exactly as it is."""
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    end = text.index("\n---", 3)
    head, rest = text[:end], text[end:]
    line = f"{key}: {yaml_scalar(value)}"
    pattern = re.compile(rf"^{re.escape(key)}:.*$", re.M)
    head = pattern.sub(line, head, count=1) if pattern.search(head) else f"{head}\n{line}"
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(head + rest)


# --------------------------------------------------------------------------- #
# The registry: every make and product, for matching names
# --------------------------------------------------------------------------- #

class Registry:
    def __init__(self, repo_root: str):
        self.repo_root = repo_root
        self.makes, self.products = {}, {}
        makes_dir = os.path.join(repo_root, MAKES_DIR)
        products_dir = os.path.join(repo_root, PRODUCTS_DIR)
        for f in sorted(_listdir(makes_dir)):
            if f.endswith(".md"):
                self.makes[f[:-3]] = frontmatter(os.path.join(makes_dir, f))
        for make in sorted(_listdir(products_dir)):
            folder = os.path.join(products_dir, make)
            if os.path.isdir(folder):
                for f in sorted(os.listdir(folder)):
                    if f.endswith(".md"):
                        self.products[f"{make}/{f[:-3]}"] = frontmatter(os.path.join(folder, f))
        self._make_of, self._product_of = {}, {}
        for make, record in self.makes.items():
            for name in [make, record.get("name") or "", *(record.get("aliases") or [])]:
                self._make_of.setdefault(name_key(name), make)
        for pid, record in self.products.items():
            make, slug = pid.split("/", 1)
            for name in [str(record.get("model") or ""), *(record.get("aliases") or []), slug]:
                self._product_of.setdefault((make, name_key(name)), pid)

    def make_id(self, name: str):
        """The make record a name means, or None."""
        return self._make_of.get(name_key(name)) if name_key(name) else None

    def product_id(self, make_id: str, model: str):
        name = name_key(model)
        if not make_id or not name or name == "various":
            return None
        return self._product_of.get((make_id, name))

    def resolve(self, manufacturer: str, model: str):
        return self.product_id(self.make_id(manufacturer), model)

    def headline(self, row: dict):
        """The product a row is about: {"id", "make", "make_name", "model",
        "new_make", "new_product"}, or None when it names none (no Manufacturer,
        Model blank or `Various`, a lesson or an issue)."""
        manufacturer = (row.get("Manufacturer") or "").strip()
        model = (row.get("Model") or "").strip()
        if (not manufacturer or name_key(model) in ("", "various")
                or pl.is_publication_issue(row) or course_lessons.is_lesson(row)):
            return None
        make = self.make_id(manufacturer)
        make_name = self.makes[make].get("name") if make else _known_make_name(manufacturer)
        make = make or slugify(make_name)
        found = self.product_id(make, model)
        product = found or f"{make}/{slugify(model)}"
        if not slugify(make) or not slugify(model):
            return None
        return {"id": product, "make": make, "make_name": make_name, "model": model,
                "new_make": make not in self.makes, "new_product": product not in self.products}

    def suggest(self, row: dict):
        """(product ids, headline first; the covered names with no record)."""
        ids, unresolved = [], []
        head = self.headline(row)
        if head:
            ids.append(head["id"])
        for make, model in pl.parse_cameras_covered(row.get("CamerasCovered", "")):
            found = self.resolve(make, model)
            if found:
                ids.append(found)
            elif name_key(model) not in ("", "various"):
                unresolved.append(f"{make} {model}".strip())
        return list(dict.fromkeys(ids)), unresolved


def _listdir(path: str) -> list:
    return os.listdir(path) if os.path.isdir(path) else []


def _known_make_name(manufacturer: str) -> str:
    """A make with no record: its name as taxonomy/makes.json spells it, if
    that lists it, else as the row does."""
    key = name_key(manufacturer)
    for entry in vocabularies.MAKES:
        if key in {name_key(n) for n in [entry["name"], *entry.get("aliases", [])]}:
            return entry["name"]
    return manufacturer


def create_headline(repo_root: str, row: dict, dry_run: bool = False) -> list:
    """Write the records for a row's headline product (and its make) when it has
    none: only the headline, and only when Products leads with it. Returns the
    paths written (or that a dry run would write), relative to the repo."""
    ids = product_ids(row)
    if not ids or os.path.isfile(product_path(repo_root, ids[0])):
        return []
    head = Registry(repo_root).headline(row)
    if not head or head["id"] != ids[0]:
        return []
    written = []
    if head["new_make"]:
        entry = next((m for m in vocabularies.MAKES if m["name"] == head["make_name"]), {})
        path = make_path(repo_root, head["make"])
        if not dry_run:
            write_record(path, {"name": head["make_name"], "aliases": entry.get("aliases", [])})
        written.append(os.path.relpath(path, repo_root))
    path = product_path(repo_root, head["id"])
    if not dry_run:
        write_record(path, {"model": head["model"], "productType": product_type(row)})
    written.append(os.path.relpath(path, repo_root))
    return written


def unmade_products(repo_root: str, row: dict) -> list:
    """The row's product ids with no record that create_headline won't make
    either: the ones that would fail the site's build."""
    made = {os.path.join(repo_root, p) for p in create_headline(repo_root, row, dry_run=True)}
    return [p for p in missing_products(repo_root, row)
            if product_path(repo_root, p) not in made]


def product_type(row: dict) -> str:
    """The row's ProductType as a product record takes it (legacy slugs mapped)."""
    value = (row.get("ProductType") or "").strip()
    return pl.LEGACY_PRODUCT_TYPES.get(value, value)


def _headline_record(repo_root: str, row: dict):
    """(id, path) of the row's headline product when Products leads with it and
    it has a record, else None."""
    ids = product_ids(row)
    if not ids:
        return None
    path = product_path(repo_root, ids[0])
    if not os.path.isfile(path):
        return None
    head = Registry(repo_root).headline(row)
    return (ids[0], path) if head and head["id"] == ids[0] else None


def type_mismatch(repo_root: str, row: dict):
    """(headline id, its productType) when that isn't the row's ProductType."""
    found = _headline_record(repo_root, row)
    wanted = product_type(row)
    if not found or wanted not in pl.PRODUCT_TYPES:
        return None
    current = frontmatter(found[1]).get("productType")
    return (found[0], current) if current != wanted else None


def reclassify(repo_root: str, row: dict, dry_run: bool = False):
    """Give the row's headline product the row's ProductType, when it has a
    record of another type: a correction is how a product is reclassified.
    Returns (product id, old type), or None if nothing changes."""
    mismatch = type_mismatch(repo_root, row)
    if mismatch and not dry_run:
        set_field(product_path(repo_root, mismatch[0]), "productType", product_type(row))
    return mismatch


def make_model_pairs(repo_root: str, skip_types=("lenses",)) -> list:
    """[make name, model] for every product record, for guessing models from
    filenames. Lenses are left out: their designations ("50mm f/1.4") would
    match all over the place."""
    registry = Registry(repo_root)
    pairs = []
    for pid, record in registry.products.items():
        if record.get("productType") in skip_types or not record.get("model"):
            continue
        make = pid.split("/")[0]
        pairs.append([registry.makes.get(make, {}).get("name") or make, str(record["model"])])
    return pairs
