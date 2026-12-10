"""
The Internet Archive side of `process`, apart from the upload itself:

  adopt    (--adopt) a ready row whose upload reached IA but whose ArchiveId was
           never recorded — claimed only once IA lists our file
  correct  a `corrected` row: edited in the app since it went to IA. Only the
           fields that differ go to IA (the site reads the row itself), and it
           returns to the state its dates record. A row naming a product with
           no record waits, since the site would fail to build
  check    uploaded → archived once IA has generated the thumbnail the site needs.
           IA never says how long that takes, so a row just waits here, reported
           with its age. --rederive re-submits the derive for stuck items

IA lowercases metadata keys and turns one-element lists into scalars, so
metadata is compared loosely (same_value).
"""

import datetime as dt

import clashes
import process_library as pl

from . import rename, site_records

# An item IA still doesn't have this long after upload almost certainly didn't
# stick; younger than this, "missing" is normally just IA being slow.
MISSING_AFTER_DAYS = 2
NOTE_PREFIX = "ia:"
# Set when an item is created and never sent by a correction. IA's curators
# move items between collections (e.g. into `manuals`), and we aren't allowed
# to take an item out of one: a patch with `collection` fails outright.
UPLOAD_ONLY_FIELDS = ("collection", "mediatype")
NOTE_SEPARATOR = " | "


def archive_id(row) -> str:
    return (row.get("ArchiveId") or "").strip()


def settled_state(row) -> str:
    """Where an on-IA row belongs, read from the dates each stage stamps —
    what a corrected row returns to."""
    if (row.get("RepoUpdated") or "").strip():
        return "processed"
    if (row.get("ArchiveThumbnail") or "").strip():
        return "archived"
    return "uploaded"


# --------------------------------------------------------------------------- #
# adopt
# --------------------------------------------------------------------------- #

def adopt(ctx):
    todo = [r for r in ctx.select("ready") if not archive_id(r) and pl.build_archive_id(r)]
    ctx.progress.stage("adopt", "Looking for unrecorded uploads", len(todo))
    adopted = 0
    for n, row in enumerate(todo, 1):
        identifier = pl.build_archive_id(row)
        ctx.progress.item(n, identifier)
        # An item another row already has is that row's, however well it matches.
        taken = clashes.clashes(row, ctx.rows)
        if taken:
            print(f"  skip {identifier}: " + "; ".join(taken))
            continue
        try:
            status, detail, has_thumb = pl.verify_archive_row(row, identifier)
        except Exception as exc:                       # noqa: BLE001
            print(f"  ! {identifier}: {exc}")
            continue
        # Not there is the normal case — it just hasn't been uploaded.
        if status != "indexed":
            continue
        # Only claim an item whose file is listed: that's the evidence it's ours
        # and not a stranger's identifier collision.
        print(f"  {'would adopt' if ctx.dry_run else 'adopted'} {identifier}  ({detail})")
        adopted += 1
        if ctx.dry_run:
            continue
        row["ArchiveId"] = identifier
        row["ArchiveVerified"] = ctx.today
        if has_thumb:
            row["ArchiveThumbnail"] = ctx.today
        row["State"] = settled_state(row)
        ctx.save()
    print(f"adopt: {adopted} of {len(todo)} ready row(s) were already on IA.")


# --------------------------------------------------------------------------- #
# correct
# --------------------------------------------------------------------------- #

def same_value(a, b) -> bool:
    norm = lambda v: [str(x).strip() for x in (v if isinstance(v, list) else [v])]  # noqa: E731
    return norm(a) == norm(b)


def metadata_patch(identifier: str, row: dict) -> tuple:
    """(patch, live): the fields IA has that differ from the row's, plus the
    retired fields still on the item (an empty string deletes a field)."""
    from internetarchive import get_item

    live = {k.lower(): v for k, v in get_item(identifier).metadata.items()}
    want = {k: v for k, v in pl.build_ia_metadata(row).items()
            if k.lower() not in UPLOAD_ONLY_FIELDS}
    patch = {k: v for k, v in want.items() if not same_value(live.get(k.lower()), v)}
    patch.update({k: "" for k in pl.IA_RETIRED_FIELDS if live.get(k)})
    return patch, live


def send_patch(identifier: str, patch: dict):
    from internetarchive import get_item

    resp = get_item(identifier).modify_metadata(patch)
    if getattr(resp, "status_code", 200) != 200:
        raise RuntimeError(f"HTTP {resp.status_code}: {getattr(resp, 'text', '')[:200]}")


def correct(ctx):
    todo = [r for r in ctx.select(pl.CORRECTED) if archive_id(r)]
    if not todo:
        print("correct: no corrections to send.")
        return
    ctx.progress.stage("correct", "Sending corrections", len(todo))
    sent = unchanged = failed = 0
    for n, row in enumerate(todo, 1):
        identifier = archive_id(row)
        ctx.progress.item(n, identifier)
        back_to = settled_state(row)
        try:
            # A PDF not named after its item is renamed; checked before anything
            # is sent, so a clash or an ambiguous item leaves the row untouched.
            step = rename.plan(identifier, row)
            if step:
                taken = rename.clash(row, step["output_path"], ctx.rows)
                if taken:
                    raise RuntimeError("; ".join(taken)
                                       + " — the row that has it needs looking at first")
            # The site lists a processed row on its Products' pages, and fails
            # to build if one has no record, so that's checked before IA is. A
            # new headline gets its record (create_headline), so it's not missing.
            missing = site_records.unmade_products(ctx.repo_root, row)
            if missing:
                raise RuntimeError(f"Products names {', '.join(missing)}, with no record "
                                   f"in {site_records.PRODUCTS_DIR}/")
            patch, live = metadata_patch(identifier, row)
            if patch:
                print(f"  {'would update' if ctx.dry_run else 'update'} {identifier}")
                for k in sorted(patch):
                    print(f"         {k}: {live.get(k.lower())!r} -> {patch[k]!r}"
                          + ("   (remove)" if patch[k] == "" else ""))
            elif not step:
                print(f"  ok     {identifier}: IA already matches")
            else:
                print(f"  rename {identifier}")
            # The site reads the row itself, so once IA has it there's nothing
            # more to send.
            if patch and not ctx.dry_run:
                send_patch(identifier, patch)
            if step:
                rename.apply(ctx, identifier, row, step)      # changes nothing on a dry run
            for path in site_records.create_headline(ctx.repo_root, row, dry_run=ctx.dry_run):
                print(f"         site: {'would write' if ctx.dry_run else 'write'} {path}")
            # Changing a row's product type reclassifies its headline product (and
            # so every document listing it). Only a correction that changes it on
            # IA does: correcting anything else leaves the product alone.
            if "producttype" in patch:
                moved = site_records.reclassify(ctx.repo_root, row, dry_run=ctx.dry_run)
                if moved:
                    print(f"         site: {'would make' if ctx.dry_run else 'make'} "
                          f"{moved[0]} a {site_records.product_type(row)} product "
                          f"(was {moved[1]})")
        except Exception as exc:                        # noqa: BLE001
            # Left corrected, so the next run tries again.
            print(f"  FAILED {identifier}: {exc}")
            failed += 1
            continue
        sent += bool(patch or step)
        unchanged += not (patch or step)
        print(f"         {'would return' if ctx.dry_run else 'returned'} to {back_to}")
        if not ctx.dry_run:
            row["State"] = back_to
            ctx.save()
    verb = "would update" if ctx.dry_run else "updated"
    print(f"correct: {verb} {sent} on IA, {unchanged} already current, {failed} failed.")


# --------------------------------------------------------------------------- #
# check
# --------------------------------------------------------------------------- #

def days_since(date: str, today: str):
    try:
        return (dt.date.fromisoformat(today) - dt.date.fromisoformat(date)).days
    except (TypeError, ValueError):
        return None


def set_note(row: dict, text: str):
    """Replace this module's `ia: …` segment of Notes (or drop it with text="")."""
    segments = [s for s in (row.get("Notes") or "").split(NOTE_SEPARATOR)
                if s.strip() and not s.strip().startswith(NOTE_PREFIX)]
    if text:
        segments.append(f"{NOTE_PREFIX} {text}")
    row["Notes"] = NOTE_SEPARATOR.join(segments)


def check(ctx):
    todo = ctx.select("uploaded")
    if not todo:
        print("check: nothing waiting on IA.")
        return
    ctx.progress.stage("check", "Checking IA for thumbnails", len(todo))
    archived, waiting = 0, []
    for n, row in enumerate(todo, 1):
        identifier = archive_id(row)
        ctx.progress.item(n, identifier)
        try:
            status, detail, has_thumb = pl.verify_archive_row(row, identifier)
        except Exception as exc:                        # noqa: BLE001
            status, detail, has_thumb = "error", str(exc), False
        if ctx.dry_run:
            pass
        elif status == "indexed":
            row["ArchiveVerified"] = row.get("ArchiveVerified") or ctx.today
        if has_thumb and not ctx.dry_run:
            row["ArchiveThumbnail"] = ctx.today
        # Linking needs both: the file listed (its size is recorded) and the
        # thumbnail (the site shows it).
        if status == "indexed" and has_thumb:
            archived += 1
            print(f"  ✓ {identifier}: thumbnail ready")
            if not ctx.dry_run:
                row["State"] = "archived"
                set_note(row, "")
                ctx.save()
            continue

        age = days_since(row.get("ArchiveUploaded"), ctx.today)
        waiting.append((row, status, detail, age))
        if status == "missing" and age is not None and age >= MISSING_AFTER_DAYS:
            set_note(row, f"not on IA {age} days after upload (checked {ctx.today})")
        if ctx.args.rederive and status in ("indexed", "pending"):
            rederive(identifier, ctx.dry_run)
        if not ctx.dry_run:
            ctx.save()

    print(f"check: {archived} now archived, {len(waiting)} still waiting on IA.")
    for row, status, detail, age in waiting:
        when = (f"uploaded {row['ArchiveUploaded']}, {age} day(s) ago" if age is not None
                else "upload date not recorded")
        print(f"  … {archive_id(row)}  [{status}] {detail}; {when}")
    if any(status == "missing" for _, status, _, _ in waiting):
        print("         'missing' for more than a day or two means the upload didn't "
              "stick: set the row back to ready, clear ArchiveId by hand, and re-run.")
    if waiting and not ctx.args.rederive:
        print("         IA normally adds the thumbnail within hours. Items stuck for "
              "longer: re-run with --rederive.")


def rederive(identifier: str, dry_run: bool = False) -> bool:
    """Re-submit derive.php for an item with no thumbnail. An ERRORED derive just
    runs again; one that COMPLETED without a thumbnail needs remove_derived, or
    IA skips every step whose outputs already exist. Items with a task already
    queued or running are left alone. True if a derive was (or would be) sent."""
    from internetarchive import get_item

    try:
        item = get_item(identifier)
        summary = item.get_task_summary()
    except Exception as exc:                            # noqa: BLE001
        print(f"         ! rederive: could not read {identifier} ({exc})")
        return False
    pending = (summary.get("queued", 0) or 0) + (summary.get("running", 0) or 0)
    if pending:
        print(f"         rederive: {pending} task(s) already queued/running, leaving it")
        return False
    errored = (summary.get("error", 0) or 0) > 0
    remove = None if errored else "*"
    what = "re-running failed derive" if errored else "forcing a full rebuild"
    if dry_run:
        print(f"         rederive: would submit derive.php ({what})")
        return True
    try:
        resp = item.derive(remove_derived=remove)
    except Exception as exc:                            # noqa: BLE001
        print(f"         ! rederive: submit failed ({exc})")
        return False
    ok = getattr(resp, "status_code", 0) in (200, 201)
    print(f"         rederive: {what} — HTTP {getattr(resp, 'status_code', '?')}")
    return ok
