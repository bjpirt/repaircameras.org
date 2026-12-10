"""
What the importer reads from the site's records in the repo's `data/`:

  data/makes/{make}.md            name, aliases
  data/products/{make}/{model}.md model, productType; its id is {make}/{model}
  data/series/{slug}.md           a periodical or course

The site builds its pages from these and from library.json's published rows
(lib/catalog.ts). A row's `Products` column lists the product ids it's listed
under, headline first; one naming a product with no record fails the site's
build, so linking refuses it (repo.link) and the consistency check reports it.

The records are markdown with YAML frontmatter. Only flat `key: value` scalars
are read here (no YAML dependency): that's all the importer needs from them.
"""

import os
import re

PRODUCTS_DIR = os.path.join("data", "products")
MAKES_DIR = os.path.join("data", "makes")
SERIES_DIR = os.path.join("data", "series")
SEPARATOR = ","


def product_ids(row: dict) -> list:
    """The row's Products, headline first."""
    return [p.strip() for p in (row.get("Products") or "").split(SEPARATOR) if p.strip()]


def product_path(repo_root: str, product_id: str) -> str:
    return os.path.join(repo_root, PRODUCTS_DIR, f"{product_id}.md")


def missing_products(repo_root: str, row: dict) -> list:
    """The row's product ids that have no record."""
    return [p for p in product_ids(row) if not os.path.isfile(product_path(repo_root, p))]


def has_series(repo_root: str, slug: str) -> bool:
    return os.path.isfile(os.path.join(repo_root, SERIES_DIR, f"{slug}.md"))


def frontmatter(path: str) -> dict:
    """The flat scalar `key: value` lines of a record's frontmatter, unquoted.
    Lists and nested values are skipped."""
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    match = re.match(r"---\n(.*?)\n---", text, re.S)
    if not match:
        return {}
    fields = {}
    for line in match.group(1).splitlines():
        m = re.match(r"([A-Za-z][\w-]*):\s*(.+?)\s*$", line)
        if not m:
            continue
        value = m.group(2)
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
            if m.group(2)[0] == "'":
                value = value.replace("''", "'")
        fields[m.group(1)] = value
    return fields


def make_model_pairs(repo_root: str, skip_types=("lenses",)) -> list:
    """[make name, model] for every product record, for guessing models from
    filenames. Lenses are left out: their designations ("50mm f/1.4") would
    match all over the place."""
    makes_dir = os.path.join(repo_root, MAKES_DIR)
    products_dir = os.path.join(repo_root, PRODUCTS_DIR)
    names = {}
    for f in sorted(os.listdir(makes_dir)):
        if f.endswith(".md"):
            names[f[:-3]] = frontmatter(os.path.join(makes_dir, f)).get("name") or f[:-3]
    pairs = []
    for make in sorted(os.listdir(products_dir)):
        folder = os.path.join(products_dir, make)
        if not os.path.isdir(folder):
            continue
        for f in sorted(os.listdir(folder)):
            if not f.endswith(".md"):
                continue
            record = frontmatter(os.path.join(folder, f))
            if record.get("productType") in skip_types or not record.get("model"):
                continue
            pairs.append([names.get(make, make), record["model"]])
    return pairs
