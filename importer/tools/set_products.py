"""Set the library's Products column from the product migration's
document-products.json (FileID -> product ids, the headline first).

    uv run python tools/set_products.py DOCUMENT-PRODUCTS.json [--dry-run]

Run after `npx tsx bin/migrate-products.ts --out DIR`, and again at cutover on
fresh data. Rows the file doesn't list get a blank Products. The library is
backed up first and saved through its store, so a running app's edits merge.
"""
import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import process_library as pl  # noqa: E402

SEPARATOR = ", "


def products_value(ids) -> str:
    return SEPARATOR.join(ids)


def apply(rows, products: dict) -> int:
    """Set every row's Products; returns how many changed."""
    changed = 0
    for row in rows:
        value = products_value(products.get(row["FileID"], []))
        if (row.get("Products") or "") != value:
            row["Products"] = value
            changed += 1
    return changed


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("document_products")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    with open(args.document_products, encoding="utf-8") as fh:
        products = json.load(fh)
    store = pl.LibraryStore(pl.LIBRARY_PATH, pl.COLUMNS)
    rows = store.load()
    known = {r["FileID"] for r in rows}
    unknown = sorted(set(products) - known)
    if unknown:
        print(f"set_products: {len(unknown)} FileID(s) aren't in the library, e.g. {unknown[:3]}")
        return 1
    changed = apply(rows, products)
    if args.dry_run:
        print(f"set_products: would change Products on {changed} row(s)")
        return 0
    if changed:
        print(f"set_products: library backed up to {pl.backup_library('set-products')}")
        store.save(rows)
    print(f"set_products: changed Products on {changed} row(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
