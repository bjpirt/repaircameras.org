"""
Renaming a published row's PDF inside its Internet Archive item.

A row on IA keeps the file name it was uploaded with, as its OutputPath. To
change it, set the row's New filename in a correction: the correct stage then
moves the PDF to that name inside the item (IA's copy, then delete with its
derived files, as `ia move` does), gives OutputPath that file name (its folder
stays) and moves the staged copy under processed-files/ to match. The identifier never
changes: archive.org can't rename an item.

Nothing is renamed without a New filename, so a correction to the metadata alone
never moves a file.
"""

import os
from urllib.parse import quote

import process_library as pl

from . import repo


def wanted_file(row: dict) -> str:
    """The name the row's PDF should have: New filename when it's set."""
    new = (row.get("NewFilename") or "").strip()
    return pl.normalise_filename(new) if new else repo.output_file(row)


def plan(identifier: str, row: dict) -> dict | None:
    """What renaming the row's PDF involves, or None when the item and the row
    already agree. Raises when it can't be done safely."""
    originals = repo.original_pdfs(identifier)
    wanted = wanted_file(row)
    names = [f.get("name") for f in originals]
    current = next((f for f in originals if f.get("name") in (wanted, repo.output_file(row))),
                   originals[0] if len(originals) == 1 else None)
    if current is None:
        raise RuntimeError(f"can't tell which PDF on {identifier} is ours: it has {names}")
    output_path = os.path.join(os.path.dirname(pl.strip_output_root(row.get("OutputPath"))), wanted)
    if current["name"] == wanted and repo.output_file(row) == wanted:
        return None
    if current["name"] != wanted and not (row.get("NewFilename") or "").strip():
        raise RuntimeError(f"{identifier} has {current['name']!r} but the row says "
                           f"{repo.output_file(row)!r}: set its New filename to the name "
                           "it should have")
    if current["name"] != wanted and wanted in names:
        raise RuntimeError(f"{identifier} already has a {wanted!r}")
    return {"from": current["name"], "to": wanted, "size": int(current.get("size") or 0),
            "output_path": output_path}


def clash(row: dict, output_path: str, rows) -> list:
    """Other rows the new OutputPath would collide with (see clashes.py)."""
    import clashes

    return clashes.clashes({**row, "OutputPath": output_path}, rows)


def move_on_archive(identifier: str, old: str, new: str):
    """Move `old` to `new` within the item, keeping its file metadata."""
    import internetarchive as ia
    from internetarchive import get_session

    session = get_session()
    item = session.get_item(identifier)
    source = item.get_file(old)
    headers = {"x-amz-copy-source": f"/{quote(identifier)}/{quote(old)}",
               "x-amz-metadata-directive": "COPY",
               "x-archive-keep-old-version": "1"}
    request = ia.iarequest.S3Request(
        url=f"{session.protocol}//s3.us.archive.org/{quote(identifier)}/{quote(new)}",
        method="PUT", headers=headers, file_metadata=source.metadata, queue_derive=True,
        access_key=session.access_key, secret_key=session.secret_key)
    resp = session.send(request.prepare())
    if resp.status_code != 200:
        raise RuntimeError(f"copying {old!r} to {new!r} failed: HTTP {resp.status_code} "
                           f"{resp.text[:200]}")
    resp = source.delete(cascade_delete=True, headers={"x-archive-keep-old-version": "1"})
    if resp.status_code not in (200, 204):
        raise RuntimeError(f"{new!r} is there but deleting {old!r} failed: HTTP "
                           f"{resp.status_code} — delete it on archive.org")


def staged_copy(row: dict, old_name: str, size: int) -> str:
    """The row's staged PDF under processed-files/, if it's there: at its
    OutputPath or beside it under the item's name, and the size of the item's
    copy (several rows can share a stale OutputPath)."""
    old = pl.resolve_output_path(row)
    for path in (old, os.path.join(os.path.dirname(old), old_name)):
        if os.path.isfile(path) and (not size or os.path.getsize(path) == size):
            return path
    return ""


def apply(ctx, identifier: str, row: dict, step: dict) -> dict:
    """Rename on IA, then the row and its staged copy. Prints what it does and
    returns the row's new values (not applied to it on a dry run)."""
    changes = {"OutputPath": step["output_path"], "ArchiveSize": str(step["size"])}
    if step["from"] != step["to"]:
        verb = "would rename" if ctx.dry_run else "rename"
        print(f"         {verb} {step['from']} -> {step['to']} in the item")
    else:
        print(f"         {'would set' if ctx.dry_run else 'set'} OutputPath "
              f"{step['output_path']} (the item already has {step['to']})")
    staged = staged_copy(row, step["from"], step["size"])
    target = os.path.join(pl.PROCESSED, step["output_path"])
    if staged and staged != target:
        print(f"         {'would move' if ctx.dry_run else 'move'} staged "
              f"{os.path.relpath(staged, pl.PROCESSED)} -> {step['output_path']}")
    if ctx.dry_run:
        return changes
    if step["from"] != step["to"]:
        move_on_archive(identifier, step["from"], step["to"])
    row.update(changes)
    if staged and staged != target:
        os.makedirs(os.path.dirname(target), exist_ok=True)
        os.replace(staged, target)
    return changes
