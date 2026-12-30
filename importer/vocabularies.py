"""The shared vocabularies in the repo's taxonomy/ folder: product types, doc types,
topics, and products' styles, film and lens mounts, plus the rules for identifying a product type and a doc type from a
filename. And the makes and the series, whose records are in data/makes/ and
data/series/.

The site reads the same files. Their format is defined by the Zod schemas in
lib/schemas/taxonomy.ts, exported as JSON Schema to taxonomy/schemas/ (by
bin/export-taxonomy-schemas.ts); each file is validated against its schema here, so
a bad edit fails loudly rather than changing what's identified or titles quietly. Checks
between files (an identifying rule naming a doc type that doesn't exist) are the site's:
its build and tests run them.

To add a doc type or product type, edit taxonomy/*.json; to add a make alias or a
series, edit or add its record in data/. The identify brief, the app and the
derivations follow.
"""
import json
import os
import re

import jsonschema
import yaml

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TAXONOMY_DIR = os.path.join(REPO_ROOT, "taxonomy")
MAKES_DIR = os.path.join(REPO_ROOT, "data", "makes")
SERIES_DIR = os.path.join(REPO_ROOT, "data", "series")


class TaxonomyError(Exception):
    """A taxonomy file that doesn't match its schema."""


def _check(path: str, data, schema_path: str):
    """Raises TaxonomyError naming the file and every problem if data doesn't match."""
    with open(schema_path, encoding="utf-8") as f:
        schema = json.load(f)
    errors = sorted(jsonschema.Draft202012Validator(schema).iter_errors(data),
                    key=lambda e: list(e.absolute_path))
    if errors:
        problems = "; ".join(f"{'.'.join(str(p) for p in e.absolute_path) or 'file'}: {e.message}"
                             for e in errors)
        raise TaxonomyError(f"{path} is invalid: {problems}")


def load(name: str, directory: str = TAXONOMY_DIR):
    """taxonomy/<name>.json, validated against taxonomy/schemas/<name>.schema.json."""
    path = os.path.join(directory, f"{name}.json")
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    _check(path, data, os.path.join(directory, "schemas", f"{name}.schema.json"))
    return data


_FRONTMATTER = re.compile(r"\A---\n(.*?)\n---\n", re.S)


def load_records(directory: str, schema: str, taxonomy_dir: str = TAXONOMY_DIR) -> list:
    """(slug, frontmatter) for each record <directory>/<slug>.md, by slug, the
    frontmatter validated against taxonomy/schemas/<schema>.schema.json."""
    records = []
    for name in sorted(os.listdir(directory)):
        if not name.endswith(".md"):
            continue
        path = os.path.join(directory, name)
        with open(path, encoding="utf-8") as f:
            match = _FRONTMATTER.match(f.read())
        fields = (yaml.safe_load(match.group(1)) if match else None) or {}
        _check(path, fields, os.path.join(taxonomy_dir, "schemas", f"{schema}.schema.json"))
        records.append((name[:-len(".md")], fields))
    return records


def load_series(directory: str = SERIES_DIR, taxonomy_dir: str = TAXONOMY_DIR) -> list:
    """The series, from their records data/series/<slug>.md: each one's frontmatter
    with its slug, and without the cover, which only its page uses."""
    return [{"slug": slug, **{k: v for k, v in fields.items() if k != "cover"}}
            for slug, fields in load_records(directory, "series", taxonomy_dir)]


def load_makes(directory: str = MAKES_DIR, taxonomy_dir: str = TAXONOMY_DIR) -> list:
    """The makes, from their records data/makes/<make>.md: each one's name and
    aliases ({"name": "Fuji", "aliases": ["Fujica"]}; no aliases key when it has none)."""
    return [{"name": fields["name"], **({"aliases": fields["aliases"]} if fields.get("aliases") else {})}
            for _slug, fields in load_records(directory, "make", taxonomy_dir)]


PRODUCT_TYPES = load("product-types")
PRODUCT_TYPE_IDENTIFICATION = load("product-type-identification")
DOC_TYPES = load("doc-types")
SERIES = load_series()
DOC_TYPE_IDENTIFICATION = load("doc-type-identification")
MAKES = load_makes()
TOPICS = load("topics")
# What products are beyond their type (pipeline/product_specs.py)
STYLES = load("styles")
FILM = load("film")
MOUNTS = load("mounts")
