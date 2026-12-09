"""The shared vocabularies in the repo's taxonomy/ folder: product types, doc types,
series, makes and topics, plus the rules for guessing a product type and a doc type
from a filename.

The site reads the same files. Their format is defined by the Zod schemas in
lib/schemas/taxonomy.ts, exported as JSON Schema to taxonomy/schemas/ (by
bin/export-taxonomy-schemas.ts); each file is validated against its schema here, so
a bad edit fails loudly rather than changing guesses or titles quietly. Checks
between files (a guess rule naming a doc type that doesn't exist) are the site's:
its build and tests run them.

To add a doc type, series, make alias or product type, edit taxonomy/*.json — the
identify brief, the app and the derivations follow.
"""
import json
import os

import jsonschema

TAXONOMY_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "taxonomy")


class TaxonomyError(Exception):
    """A taxonomy file that doesn't match its schema."""


def load(name: str, directory: str = TAXONOMY_DIR):
    """taxonomy/<name>.json, validated against taxonomy/schemas/<name>.schema.json."""
    path = os.path.join(directory, f"{name}.json")
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    with open(os.path.join(directory, "schemas", f"{name}.schema.json"), encoding="utf-8") as f:
        schema = json.load(f)
    errors = sorted(jsonschema.Draft202012Validator(schema).iter_errors(data),
                    key=lambda e: list(e.absolute_path))
    if errors:
        problems = "; ".join(f"{'.'.join(str(p) for p in e.absolute_path) or 'file'}: {e.message}"
                             for e in errors)
        raise TaxonomyError(f"{path} is invalid: {problems}")
    return data


PRODUCT_TYPES = load("product-types")
PRODUCT_TYPE_GUESSES = load("product-type-guesses")
DOC_TYPES = load("doc-types")
SERIES = load("series")
DOC_TYPE_GUESSES = load("doc-type-guesses")
MAKES = load("makes")
TOPICS = load("topics")
