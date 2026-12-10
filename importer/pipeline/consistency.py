"""
The last thing `process` does: check that every published row, its staged copy
and its site descriptor agree. It reads local files only and changes nothing,
so it's cheap enough to run every time; what it finds is for a person to put
right (most often by correcting the row).

For a processed row it expects:

  * its PDF named after its item: OutputPath's file is the identifier without
    `repaircameras-`, plus .pdf (rename.wanted_file)
  * the staged copy at OutputPath under processed-files/, the same size as the
    item's (ArchiveSize): the upload sends the staged file itself
  * no other published row with the same OutputPath
  * site/_data/ia/<stem>.json naming the same identifier and file
"""

import json
import os
from collections import defaultdict

import process_library as pl

from . import rename, repo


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
    path = repo.descriptor_path(ctx, row)
    if not os.path.isfile(path):
        yield f"no {repo.descriptor_name(row)}"
        return
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    if data.get("identifier") != identifier:
        yield f"{repo.descriptor_name(row)} names {data.get('identifier')!r}"
    if data.get("file") != name:
        yield f"{repo.descriptor_name(row)} names file {data.get('file')!r}, the row {name!r}"


def report(ctx) -> int:
    """Print what problems() finds; returns how many."""
    found = problems(ctx)
    if not found:
        print("consistency: every published row, staged copy and descriptor agree.")
        return 0
    print(f"consistency: {len(found)} problem(s) with published rows:")
    for identifier, why in sorted(found):
        print(f"  {identifier}: {why}")
    return len(found)
