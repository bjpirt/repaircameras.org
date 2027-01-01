"""
Keeping a published row's PDF named after its Internet Archive item.

An item's identifier is `repaircameras-` plus its PDF's name (build_archive_id),
so a published PDF is always `<identifier without the prefix>.pdf`. When the
item holds a PDF under another name (an old upload, or one named before the
rules changed), correcting the row puts it right: the correct stage moves the
PDF to that name inside the item (IA's copy, then delete with its derived files,
as `ia move` does), gives OutputPath that file name (its folder stays) and moves
the staged copy under processed-files/ to match.

The name can't be chosen: the Filename on a published row must be the
identifier's. archive.org can't rename an item, so a document that needs another
name needs a new item.
"""

import os
from urllib.parse import quote

import process_library as pl

from . import repo


def wanted_file(identifier: str) -> str:
    """The name a published PDF has: its item's identifier, without the prefix."""
    return identifier.removeprefix(pl.IA_ID_PREFIX) + ".pdf"


def plan(identifier: str, row: dict) -> dict | None:
    """What renaming the row's PDF involves, or None when the item and the row
    already agree. Raises when it can't be done safely."""
    wanted = wanted_file(identifier)
    new = (row.get("NewFilename") or "").strip()
    if new and pl.normalise_filename(new) != wanted:
        raise RuntimeError(f"Filename {new!r}: a published PDF is named after its item, "
                           f"{wanted!r} (another name needs a new item)")
    originals = repo.original_pdfs(identifier)
    if not originals:
        raise RuntimeError("IA doesn't list its PDF yet, normal for some hours after an "
                           "upload: the next process tries again")
    names = [f.get("name") for f in originals]
    ours = [f for f in originals if f.get("name") in (wanted, repo.output_file(row))]
    if len(ours) == 2 and len({f.get("size") for f in ours}) == 1:
        # A move cut short between IA's copy and the delete: the same file under
        # both names. Finishing it only deletes the old one.
        old = next(f for f in ours if f.get("name") != wanted)
        output_path = os.path.join(os.path.dirname(pl.strip_output_root(row.get("OutputPath"))),
                                   wanted)
        return {"from": old["name"], "to": wanted, "size": int(old.get("size") or 0),
                "output_path": output_path, "copied": True}
    current = ours[0] if len(ours) == 1 else (originals[0] if len(originals) == 1 else None)
    if current is None:
        raise RuntimeError(f"can't tell which PDF on {identifier} is ours: it has {names}")
    if current["name"] == wanted and repo.output_file(row) == wanted:
        return None
    output_path = os.path.join(os.path.dirname(pl.strip_output_root(row.get("OutputPath"))), wanted)
    return {"from": current["name"], "to": wanted, "size": int(current.get("size") or 0),
            "output_path": output_path}


def clash(row: dict, output_path: str, rows) -> list:
    """Other rows the new OutputPath would collide with (see clashes.py)."""
    import clashes

    return clashes.clashes({**row, "OutputPath": output_path}, rows)


# Seconds to connect, and to wait for IA's answer: its copy normally answers in
# seconds, and without a limit a request it never answers hangs the run.
TIMEOUT = (30, 300)


def move_on_archive(identifier: str, old: str, new: str, copied: bool = False):
    """Move `old` to `new` within the item, keeping its file metadata. With
    `copied`, `new` is already there (an earlier move was cut short): only
    delete `old`."""
    import internetarchive as ia
    from internetarchive import get_session

    session = get_session()
    item = session.get_item(identifier)
    if not copied:
        _copy(session, item, identifier, old, new)
    # File.delete takes no timeout, so the same request is sent here.
    request = ia.iarequest.S3Request(
        url=f"{session.protocol}//s3.us.archive.org/{quote(identifier)}/{quote(old)}",
        method="DELETE", headers={"x-archive-cascade-delete": "1",
                                  "x-archive-keep-old-version": "1"},
        access_key=session.access_key, secret_key=session.secret_key)
    resp = session.send(session.prepare_request(request), timeout=TIMEOUT)
    if resp.status_code not in (200, 204):
        raise RuntimeError(f"{new!r} is there but deleting {old!r} failed: HTTP "
                           f"{resp.status_code} — the next process finishes the move")


def _copy(session, item, identifier, old, new):
    import internetarchive as ia

    source = item.get_file(old)
    headers = {"x-amz-copy-source": f"/{quote(identifier)}/{quote(old)}",
               "x-amz-metadata-directive": "COPY",
               "x-archive-keep-old-version": "1"}
    request = ia.iarequest.S3Request(
        url=f"{session.protocol}//s3.us.archive.org/{quote(identifier)}/{quote(new)}",
        method="PUT", headers=headers, file_metadata=source.metadata, queue_derive=True,
        access_key=session.access_key, secret_key=session.secret_key)
    resp = session.send(request.prepare(), timeout=TIMEOUT)
    if resp.status_code != 200:
        raise RuntimeError(f"copying {old!r} to {new!r} failed: HTTP {resp.status_code} "
                           f"{resp.text[:200]}")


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
    if step.get("copied"):
        print(f"         {'would finish' if ctx.dry_run else 'finish'} renaming "
              f"{step['from']} -> {step['to']}: delete {step['from']}")
    elif step["from"] != step["to"]:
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
        move_on_archive(identifier, step["from"], step["to"], copied=bool(step.get("copied")))
    row.update(changes)
    if staged and staged != target:
        os.makedirs(os.path.dirname(target), exist_ok=True)
        os.replace(staged, target)
    return changes
