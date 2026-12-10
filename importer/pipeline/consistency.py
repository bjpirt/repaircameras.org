"""
The last thing `process` does: check that every published row agrees with its
staged copy and with what the site needs. It reads local files only and changes nothing,
so it's cheap enough to run every time; what it finds is for a person to put
right (most often by correcting the row).

For a processed row it expects:

  * its PDF named after its item: OutputPath's file is the identifier without
    `repaircameras-`, plus .pdf (rename.wanted_file)
  * the staged copy at OutputPath under processed-files/, the same size as the
    item's (ArchiveSize): the upload sends the staged file itself
  * no other published row with the same OutputPath
  * its thumbnail, site/_data/ia/<stem>.jpg (the site shows a placeholder
    without one)
  * a record in data/products/ for every id in Products (the site's build
    fails without one)
  * its headline product of the row's ProductType: the product's record decides
    where it's listed, so a disagreement means one of them is wrong
"""

import os
from collections import defaultdict

import process_library as pl

from . import rename, repo, site_records


def problems(ctx) -> list:
    """(identifier, what's wrong) for every published row that disagrees."""
    published = [r for r in ctx.rows
                 if r.get("State") == "processed" and (r.get("ArchiveId") or "").strip()]
    by_path = defaultdict(list)
    for row in published:
        by_path[pl.strip_output_root(row.get("OutputPath"))].append(row["ArchiveId"])
    found = []
    for row in published:
        identifier = row["ArchiveId"].strip()
        found += [(identifier, why) for why in _row_problems(ctx, row, identifier, by_path)]
    return found


def _row_problems(ctx, row, identifier, by_path):
    name = repo.output_file(row)
    wanted = rename.wanted_file(identifier)
    if name != wanted:
        yield f"PDF is {name}, not {wanted}: correct the row to rename it"
    others = [i for i in by_path[pl.strip_output_root(row.get("OutputPath"))] if i != identifier]
    if others:
        yield f"OutputPath {row.get('OutputPath')} is also {', '.join(others)}'s"
    staged = pl.resolve_output_path(row)
    if not os.path.isfile(staged):
        yield f"no staged copy at {row.get('OutputPath')}"
    elif row.get("ArchiveSize") and str(os.path.getsize(staged)) != str(row["ArchiveSize"]):
        yield (f"staged copy is {os.path.getsize(staged)} bytes, the item's "
               f"{row['ArchiveSize']}: not the copy that was uploaded")
    if not os.path.isfile(repo.thumbnail_path(ctx.repo_root, row)):
        yield f"no thumbnail {repo.REPO_IA_SUBDIR}/{repo.document_id(row)}.jpg"
    for product in site_records.missing_products(ctx.repo_root, row):
        yield f"lists {product}, which has no record in {site_records.PRODUCTS_DIR}/"
    for proposal in site_records.proposals(row):
        yield (f"proposes {site_records.format_entry(proposal)}, which has no record yet: "
               "correct the row to make it")
    wanted = site_records.headline_fields(row, site_records.Registry(ctx.repo_root))
    head = site_records.headline_entry(row)
    if wanted.get("ProductType") and wanted["ProductType"] != site_records.product_type(row):
        yield (f"ProductType {site_records.product_type(row)}, but its product {head} is "
               f"{wanted['ProductType']}: correct the row to move it")


def report(ctx) -> int:
    """Print what problems() finds; returns how many."""
    found = problems(ctx)
    if not found:
        print("consistency: every published row, staged copy, thumbnail and product agree.")
        return 0
    print(f"consistency: {len(found)} problem(s) with published rows:")
    for identifier, why in sorted(found):
        print(f"  {identifier}: {why}")
    return len(found)
