"""
The site's records in the repo's `data/`, as the importer reads and adds to them:

  data/makes/{make}.md            name, aliases
  data/products/{make}/{model}.md model, productType, aliases, and its specs (styles,
                                  film…: product_specs.py); its id is {make}/{model}
  data/series/{slug}.md           a periodical or course

The site builds its pages from these and from library.json's published rows
(lib/catalog.ts). A row lists products in two columns, each a comma-separated list:

  Products         what the document covers, the headline first ("nikon/f2, nikon/f2as")
  RelatedProducts  what it's useful for but doesn't cover (a motor drive's bodies)

An entry is a product id (a record's path under data/products/) or, for a product
with no record yet, a proposal "(Make, Model, product-type)". Proposals are made
into records when the row is made ready (`realise_proposals`); a published row
holds ids only, and one naming a product with no record fails the site's build.

A row's make, model and product type are its headline's: the first entry in
Products, its record's names and type or the proposal's own (`product_of`). The
library stores none of the three. Issues and lessons have no headline. Any other
row with no products is either not identified yet or, once confirmed, a Library
document: one not about any product (a book on bellows, a table of register
distances), listed on the site's /library/ page (`is_library`).

Names are matched as the product migration matched them (`name_key`: "AE-1" =
"AE1", "Voigtländer" = "voigtlander"), over each make's name and aliases and each
product's model, aliases and id.

The records are markdown with YAML frontmatter. The importer reads only flat
scalars, lists of strings and maps of scalars (no YAML dependency), and writes new records and
single fields the same way.
"""

import json
from contextlib import contextmanager
import os
import re
import threading
import unicodedata

import course_lessons
import process_library as pl

from . import product_specs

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


LISTS = ("Products", "RelatedProducts")
# A proposal "(Make, Model, type)", whose model may hold one level of brackets
# ("24-60mm f/2.8 EX DG (Nikon)"), or an id
_ENTRY = re.compile(r"\(((?:[^()]|\([^()]*\))*)\)|([^,()]+)")


def parse_entries(value: str) -> list:
    """A product list's entries in order: an id as a str, a proposal as a
    (make, model, product type) tuple."""
    entries = []
    for proposal, plain in _ENTRY.findall(value or ""):
        if proposal:
            bits = [b.strip() for b in proposal.split(SEPARATOR)]
            entries.append(tuple((bits + ["", "", ""])[:2]) + (SEPARATOR.join(bits[2:]).strip(),))
        elif plain.strip():
            entries.append(plain.strip())
    return entries


def format_entry(entry) -> str:
    return f"({entry[0]}, {entry[1]}, {entry[2]})" if isinstance(entry, tuple) else entry


def join_entries(entries) -> str:
    """Entries once each (a proposal matching another by folded name counts once)."""
    seen, out = set(), []
    for e in entries:
        key = (name_key(e[0]), name_key(e[1])) if isinstance(e, tuple) else e
        if key not in seen:
            seen.add(key)
            out.append(format_entry(e))
    return JOIN.join(out)


def product_ids(row: dict, column: str = "Products") -> list:
    """The ids in one of the row's product lists, in order (proposals left out)."""
    return [e for e in parse_entries(row.get(column)) if isinstance(e, str)]


def all_ids(row: dict) -> list:
    """Every id the row lists, Products then RelatedProducts."""
    return [i for col in LISTS for i in product_ids(row, col)]


def proposals(row: dict) -> list:
    """Every proposal in the row's lists."""
    return [e for col in LISTS for e in parse_entries(row.get(col)) if isinstance(e, tuple)]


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
    """The ids in either of the row's lists that have no record."""
    return [p for p in all_ids(row) if not os.path.isfile(product_path(repo_root, p))]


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
    """A record's frontmatter: flat scalars (unquoted, as strings), lists of strings,
    in block (`- x`) or empty (`[]`) form, and maps of scalars (a focalLength's min
    and max). Anything nested deeper is skipped."""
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
        entry = re.match(r"\s+([A-Za-z][\w-]*):\s+(.+?)\s*$", line)
        if entry and current is not None and (not fields[current]
                                              or isinstance(fields[current], dict)):
            fields[current] = {**(fields[current] or {}), entry[1]: _unquote(entry[2])}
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


def field_lines(key: str, value) -> list:
    """One field as YAML lines, laid out as the site's stringifyFrontmatter does. An
    empty list has no lines: the schemas default it."""
    if isinstance(value, list):
        return [f"{key}:"] + [f"  - {yaml_scalar(v)}" for v in value] if value else []
    if isinstance(value, dict):
        return [f"{key}:"] + [f"  {k}: {yaml_scalar(v) if isinstance(v, str) else v}"
                               for k, v in value.items()] if value else []
    return [f"{key}: {yaml_scalar(value) if isinstance(value, str) else value}"]


def write_record(path: str, fields: dict):
    """A new record with no body."""
    lines = [line for key, value in fields.items() for line in field_lines(key, value)]
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("---\n" + "\n".join(lines) + "\n---\n\n\n")


def set_list(path: str, key: str, values: list):
    """Replace (or add, after the scalar fields and specs) one list field of a record's
    frontmatter, leaving the rest of the hand-written file as it is. An empty
    list removes the field."""
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    end = text.index("\n---", 3)
    lines, rest = text[:end].split("\n"), text[end:]
    block = field_lines(key, values)
    start = next((i for i, l in enumerate(lines) if re.match(rf"{re.escape(key)}:", l)), None)
    if start is None and not block:
        return
    if start is None:
        at = next((i for i, l in enumerate(lines[1:], 1)
                   if (m := re.match(r"([A-Za-z][\w-]*):\s*$", l))
                   and m[1] not in (*product_specs.FIELDS, product_specs.CHECKED)), len(lines))
        lines[at:at] = block
    else:
        stop = start + 1
        while stop < len(lines) and re.match(r"\s+-|\s*$", lines[stop]) and lines[stop].strip():
            stop += 1
        lines[start:stop] = block
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + rest)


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


def write_specs(path: str, specs: dict, checked: dict):
    """Give a product's record these specs and notes on its blank ones, after its
    productType, in place of those it has, leaving the rest of the hand-written file
    exactly as it is."""
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    end = text.index("\n---", 3)
    kept, in_spec = [], False
    for line in text[:end].split("\n"):
        if m := re.match(r"([A-Za-z][\w-]*):", line):
            in_spec = m[1] in (*product_specs.FIELDS, product_specs.CHECKED)
        if not in_spec:
            kept.append(line)
    at = next(i for i, l in enumerate(kept) if l.startswith("productType:")) + 1
    fields = [(f, specs[f]) for f in product_specs.FIELDS if f in specs]
    fields.append((product_specs.CHECKED, checked))
    kept[at:at] = [line for field, value in fields for line in field_lines(field, value)]
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(kept) + text[end:])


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

    def names(self, product_id: str):
        """(make name, model) of a product record, or None."""
        record = self.products.get(product_id)
        if record is None:
            return None
        make = product_id.split("/")[0]
        return self.makes.get(make, {}).get("name") or make, str(record.get("model") or "")

    def resolve_entry(self, entry):
        """An entry's id: itself, or a proposal's existing record (by name or alias)."""
        if isinstance(entry, str):
            return entry
        return self.resolve(entry[0], entry[1])


def _listdir(path: str) -> list:
    return os.listdir(path) if os.path.isdir(path) else []


_CURRENT = {}                 # {repo root: (signature, Registry)}
_CURRENT_LOCK = threading.Lock()


def records_signature(repo_root: str) -> tuple:
    """Every make and product record file with its size and times: changes when
    any is added, removed or edited (by the importer, the admin or by hand)."""
    out = []
    for folder in [os.path.join(repo_root, MAKES_DIR)] + [
            os.path.join(repo_root, PRODUCTS_DIR, m)
            for m in sorted(_listdir(os.path.join(repo_root, PRODUCTS_DIR)))]:
        try:
            entries = list(os.scandir(folder))
        except (FileNotFoundError, NotADirectoryError):
            continue
        for e in entries:
            if e.name.endswith(".md"):
                st = e.stat()
                out.append((e.path, st.st_size, st.st_mtime_ns, st.st_ctime_ns))
    return tuple(sorted(out))


def current_registry(repo_root: str) -> Registry:
    """The records as they are on disk now, read again only when a record file
    has changed (records_signature). For a long-running reader such as the
    library app; a Registry is never changed once built, so it can be shared."""
    signature = records_signature(repo_root)
    with _CURRENT_LOCK:
        cached = _CURRENT.get(repo_root)
    if cached and cached[0] == signature:
        return cached[1]
    registry = Registry(repo_root)
    with _CURRENT_LOCK:
        _CURRENT[repo_root] = (signature, registry)
    return registry


# --------------------------------------------------------------------------- #
# The headline
# --------------------------------------------------------------------------- #

def has_headline(row: dict) -> bool:
    """Whether the row's first product is its headline: every row but an issue
    or a lesson, which are about their series or course."""
    return not (pl.is_publication_issue(row) or course_lessons.is_lesson(row))


def is_library(row: dict) -> bool:
    """Whether the row is about no product: it could have a headline but lists
    none. Confirmed, that makes it a Library document (filed under library/, and
    listed on the site's /library/ page); before then it may just not be
    identified yet."""
    return has_headline(row) and not parse_entries(row.get("Products"))


def headline_entry(row: dict):
    """The row's headline: Products' first entry, when the row can have one."""
    if not has_headline(row):
        return None
    entries = parse_entries(row.get("Products"))
    return entries[0] if entries else None


def product_of(row: dict, registry=None) -> tuple:
    """(make, model, product type) of the row's headline: its record's, or the
    proposal's own. Blank for an issue, a lesson, a row with no products yet, or
    an id with no record (that's reported elsewhere)."""
    head = headline_entry(row)
    if head is None:
        return "", "", ""
    if isinstance(head, tuple):
        return head
    registry = registry or default_registry()
    names = registry.names(head)
    if names is None:
        return "", "", ""
    return names[0], names[1], str(registry.products[head].get("productType") or "")


def covered_names(row: dict, registry=None) -> list:
    """(make, model) of each product the row covers besides its headline, for the
    titles, descriptions and keywords: a record's names, or a proposal's."""
    registry = registry or default_registry()
    entries = parse_entries(row.get("Products"))
    if headline_entry(row) is not None:
        entries = entries[1:]
    out = []
    for e in entries:
        names = e[:2] if isinstance(e, tuple) else registry.names(e)
        if names:
            out.append(tuple(names))
    return out


_REGISTRY = {}


def default_registry():
    """The records of the checkout the importer sits in, read once per run
    (forget_registry() after writing one)."""
    import vocabularies
    if "default" not in _REGISTRY:
        _REGISTRY["default"] = Registry(vocabularies.REPO_ROOT)
    return _REGISTRY["default"]


def forget_registry():
    _REGISTRY.clear()


@contextmanager
def using(registry):
    """Read rows' products from these records for a while (a migration's or a
    test's), instead of the checkout's."""
    saved = _REGISTRY.get("default")
    _REGISTRY["default"] = registry
    try:
        yield registry
    finally:
        if saved is None:
            _REGISTRY.pop("default", None)
        else:
            _REGISTRY["default"] = saved


# --------------------------------------------------------------------------- #
# Making and changing records
# --------------------------------------------------------------------------- #

def create_product(repo_root: str, make: str, model: str, ptype: str,
                   aliases=(), specs=None, dry_run: bool = False):
    """The id of the product a make and model name, writing its record (and the
    make's, for a new make) when there's none; `specs` are product_specs.parse's. Returns (id, paths written)."""
    registry = Registry(repo_root)
    found = registry.resolve(make, model)
    if found:
        return found, []
    if ptype not in pl.PRODUCT_TYPES:
        raise ValueError(f"{make} {model}: {ptype!r} isn't a product type")
    make_id = registry.make_id(make) or slugify(make)
    if not make_id or not slugify(model):
        raise ValueError(f"({make}, {model}) doesn't name a product")
    product_id = f"{make_id}/{slugify(model)}"
    if product_id in registry.products:
        raise ValueError(f"{make} {model} would be {product_id}, which is "
                         f"{' '.join(registry.names(product_id))}: give it another name")
    written = []
    if make_id not in registry.makes:
        written.append(make_path(repo_root, make_id))
        if not dry_run:
            write_record(written[-1], {"name": make})
    written.append(product_path(repo_root, product_id))
    if not dry_run:
        write_record(written[-1], {"model": model, "productType": ptype, **(specs or {}),
                                   "aliases": [a for a in aliases if a]})
        forget_registry()
    return product_id, [os.path.relpath(p, repo_root) for p in written]


def realise_proposals(repo_root: str, row: dict, dry_run: bool = False) -> list:
    """Make each proposal in the row's lists a record (or find the one it names)
    and put its id in its place. Returns the paths written."""
    written = []
    for col in LISTS:
        entries = parse_entries(row.get(col))
        if not any(isinstance(e, tuple) for e in entries):
            continue
        ids = []
        for e in entries:
            if isinstance(e, tuple):
                pid, paths = create_product(repo_root, *e, dry_run=dry_run)
                written += paths
                ids.append(pid)
            else:
                ids.append(e)
        if not dry_run:
            row[col] = join_products(ids)
    return written


def set_product_type(repo_root: str, product_id: str, ptype: str) -> list:
    """Reclassify a product: every row it heads follows when next derived. The specs
    its new type can't have would fail the site's build, so they come off, as do the
    notes on blank ones, which were about the old type; returns the specs' labels."""
    if ptype not in pl.PRODUCT_TYPES:
        raise ValueError(f"{ptype!r} isn't a product type")
    path = product_path(repo_root, product_id)
    record = frontmatter(path)
    if record.get("productType") == ptype:
        return []
    specs, removed = product_specs.fit(ptype, product_specs.read(record))
    set_field(path, "productType", ptype)
    if removed or product_specs.read_checked(record):
        write_specs(path, specs, {})
    forget_registry()
    return removed


def set_specs(repo_root: str, product_id: str, fields: dict) -> dict:
    """Replace a product's specs with those typed in the app (product_specs.parse),
    dropping the notes on those now filled in. Returns the specs; raises ValueError when its type can't have one."""
    path = product_path(repo_root, product_id)
    record = frontmatter(path)
    specs = product_specs.parse(str(record.get("productType") or ""), fields)
    write_specs(path, specs, product_specs.still_blank(product_specs.read_checked(record), specs))
    forget_registry()
    return specs


def add_aliases(repo_root: str, product_id: str, names) -> list:
    """Add names to a product's aliases (those it doesn't already answer to),
    leaving the rest of its file as it is. Returns the names added."""
    path = product_path(repo_root, product_id)
    record = frontmatter(path)
    known = {name_key(n) for n in [str(record.get("model") or ""), *(record.get("aliases") or [])]}
    new = [n for n in names if name_key(n) not in known]
    if new:
        set_list(path, "aliases", list(record.get("aliases") or []) + new)
        forget_registry()
    return new


def make_model_pairs(repo_root: str, skip_types=("lenses",)) -> list:
    """[make name, model] for every product record, for identifying models from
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
