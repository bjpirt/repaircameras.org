"""The shared vocabularies in the repo's taxonomy/ folder: product types, doc types,
makes and topics, plus the rules for guessing a product type and a doc type from a
filename. And the series, whose records are in data/series/.

The site reads the same files. Their format is defined by the Zod schemas in
lib/schemas/taxonomy.ts, exported as JSON Schema to taxonomy/schemas/ (by
bin/export-taxonomy-schemas.ts); each file is validated against its schema here, so
a bad edit fails loudly rather than changing guesses or titles quietly. Checks
between files (a guess rule naming a doc type that doesn't exist) are the site's:
its build and tests run them.

To add a doc type, make alias or product type, edit taxonomy/*.json; to add a
series, add its record to data/series/. The identify brief, the app and the
derivations follow.
"""
import json
import os
import re

import jsonschema
import yaml

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TAXONOMY_DIR = os.path.join(REPO_ROOT, "taxonomy")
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


def load_series(directory: str = SERIES_DIR, taxonomy_dir: str = TAXONOMY_DIR) -> list:
    """The series, from their records data/series/<slug>.md, by slug: each record's
    frontmatter, validated against taxonomy/schemas/series.schema.json, with its slug
    and without the cover, which only its page uses."""
    series = []
    for name in sorted(os.listdir(directory)):
        if not name.endswith(".md"):
            continue
        path = os.path.join(directory, name)
        with open(path, encoding="utf-8") as f:
            match = _FRONTMATTER.match(f.read())
        fields = (yaml.safe_load(match.group(1)) if match else None) or {}
        _check(path, fields, os.path.join(taxonomy_dir, "schemas", "series.schema.json"))
        fields.pop("cover", None)
        series.append({"slug": name[:-len(".md")], **fields})
    return series


PRODUCT_TYPES = load("product-types")
PRODUCT_TYPE_GUESSES = load("product-type-guesses")
DOC_TYPES = load("doc-types")
SERIES = load_series()
DOC_TYPE_GUESSES = load("doc-type-guesses")
MAKES = load("makes")
TOPICS = load("topics")
