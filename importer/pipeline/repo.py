"""
archived → processed: point the repaircameras.org site at the Internet Archive copy.

For each archived row: write site/_data/ia/<stem>.json + .jpg (IA's thumbnail) and
link it from its camera or lens page (site_pages.py). Changes are left uncommitted in the checkout for review.

refresh_descriptor() is the correction path: a processed row corrected to fix its
metadata gets its descriptor's title/description (and issue fields) rewritten, and
its file name and size if the correction renamed its PDF.

A row on IA has one PDF in its item, named as its OutputPath's file: that's how it
was uploaded, and a correction that renames it updates both together. Linking
refuses a row where the two disagree rather than guessing which file is ours.
"""

import json
import os

import process_library as pl

# Where the repo keeps its IA-hosted file descriptors (see site/_data/ia.js).
# Keyed by the bare filename stem.
REPO_IA_SUBDIR = os.path.join("site", "_data", "ia")
# One descriptor per publication (hand-written site copy). We only check that the
# run an issue claims to belong to exists.
REPO_PUBLICATIONS_SUBDIR = os.path.join("site", "_data", "publications")
IA_THUMB_URL = "https://archive.org/download/{id}/" + pl.IA_THUMB


def descriptor_stem(row: dict) -> str:
    """The descriptor's key: the IA identifier without its prefix, so renaming
    the PDF never moves it. A row not yet on IA falls back to the name
    build_archive_id would give it."""
    identifier = (row.get("ArchiveId") or "").strip() or pl.build_archive_id(row)
    return identifier.removeprefix(pl.IA_ID_PREFIX)


def output_file(row: dict) -> str:
    """The name of the row's PDF: its OutputPath's file."""
    return os.path.basename(pl.strip_output_root(row.get("OutputPath")))


def text_fields(row: dict) -> dict:
    """The descriptor fields that come from the row's metadata (not from IA)."""
    fields = {"title": (row.get("Title") or "").strip(),
              "description": (row.get("Description") or "").strip()}
    # An issue of a journal carries the fields that place it in its run.
    fields.update(pl.publication_fields(row))
    return fields


def original_pdfs(identifier: str) -> list:
    """The PDFs uploaded to the item. IA marks the files it derives from them
    "derivative"; ours are "original"."""
    from internetarchive import get_item

    return [f for f in get_item(identifier).files
            if str(f.get("name", "")).lower().endswith(".pdf")
            and f.get("source") == "original"]


def remote_pdf(identifier: str, row: dict) -> dict:
    """Our PDF in the item's own listing: the one named as OutputPath's file.
    Anything else means the row and the item disagree, which a correction with
    a New filename puts right, so say so rather than guess."""
    originals = original_pdfs(identifier)
    want = output_file(row)
    remote = next((f for f in originals if f.get("name") == want), None)
    if remote is None:
        raise RuntimeError(f"{identifier} has no {want!r} (it has "
                           f"{[f.get('name') for f in originals]}): set the row's New "
                           "filename to the name it should have and correct it")
    return remote


def link(ctx):
    from internetarchive import get_session
    from . import site_pages

    todo = ctx.select("archived")
    if not todo:
        print("link: nothing archived and waiting to be linked.")
        return
    repo_root = ctx.repo_root
    ia_dir = os.path.join(repo_root, REPO_IA_SUBDIR)
    session = get_session()
    ctx.progress.stage("link", "Linking on the site", len(todo))
    done = skipped = failed = 0
    unlinked, missing_runs, undated = [], {}, []

    for n, row in enumerate(todo, 1):
        identifier = (row.get("ArchiveId") or "").strip()
        stem = descriptor_stem(row)
        ctx.progress.item(n, stem or identifier)
        if not stem:
            print(f"  skip  {identifier}\n        no PublishedPath or OutputPath to key it by")
            skipped += 1
            continue
        try:
            remote = remote_pdf(identifier, row)
            descriptor = {"identifier": identifier, "file": remote["name"],
                          **text_fields(row), "size": int(remote.get("size") or 0)}
            print(f"  {'would link' if ctx.dry_run else 'link'}  {stem}")
            print(f"        + {REPO_IA_SUBDIR}/{stem}.json  "
                  f"(file {descriptor['file']}, {descriptor['size']} bytes on IA)")
            print(f"        + {REPO_IA_SUBDIR}/{stem}.jpg   (IA thumbnail)")

            # An issue reaches the site through its publication; without the run's
            # descriptor or a date it builds fine and appears nowhere, so say so.
            pub_id = descriptor.get("publication")
            if pub_id:
                placed = " ".join(x for x in (descriptor.get("date"), descriptor.get("issue")) if x)
                print(f"        · issue of {pub_id}{f' ({placed})' if placed else ''}")
                if not os.path.isfile(os.path.join(repo_root, REPO_PUBLICATIONS_SUBDIR,
                                                   f"{pub_id}.json")):
                    missing_runs.setdefault(pub_id, []).append(stem)
                    print(f"        ! no {REPO_PUBLICATIONS_SUBDIR}/{pub_id}.json — nothing "
                          "will list this issue until that run exists")
                if not descriptor.get("date"):
                    undated.append(stem)
                    print("        ! no usable IssueDate, so the site can't place it in "
                          "the run — it'll be skipped")
            # Work out which camera/lens pages should list it.
            page_actions, notes, linked = site_pages.plan_page_links(repo_root, row, stem)
            for note in notes:
                print(f"        {note}")
            if not linked:
                unlinked.append(stem)
            if ctx.dry_run:
                done += 1
                continue

            os.makedirs(ia_dir, exist_ok=True)
            resp = session.get(IA_THUMB_URL.format(id=identifier), timeout=60)
            resp.raise_for_status()
            if not resp.content:
                raise RuntimeError("IA returned an empty thumbnail")
            with open(os.path.join(ia_dir, f"{stem}.jpg"), "wb") as fh:
                fh.write(resp.content)
            write_json(os.path.join(ia_dir, f"{stem}.json"), descriptor)
            site_pages.write_actions(page_actions)

            # Only once every repo write above has succeeded.
            row["ArchiveSize"] = str(descriptor["size"])
            row["RepoUpdated"] = ctx.today
            row["State"] = "processed"
            done += 1
            ctx.save()
        except Exception as exc:             # noqa: BLE001 — report and continue
            print(f"        FAILED: {exc}")
            failed += 1

    verb = "would link" if ctx.dry_run else "linked"
    print(f"\nlink: {verb} {done}, {skipped} skipped, {failed} failed.")
    if missing_runs:
        print(f"         {len(missing_runs)} publication(s) have issues but no descriptor "
              f"in {REPO_PUBLICATIONS_SUBDIR}/:")
        for pub_id, stems in missing_runs.items():
            print(f"           {pub_id}.json  ({len(stems)} issue(s) waiting on it)")
    if undated:
        print(f"         {len(undated)} issue(s) have no usable IssueDate and won't appear "
              "in their run — correct each in the app (Reopen, fill it, Save) and re-run:")
        for stem in undated:
            print(f"           - {stem}")
    if unlinked:
        print(f"         {len(unlinked)} file(s) aren't linked from any page yet. Add each "
              "to a camera or lens page's `relatedArchives:` list:")
        for stem in unlinked:
            print(f"           - {stem}")
    if done and not ctx.dry_run:
        print("         Changes are left uncommitted in the checkout — review with "
              f"`git -C {repo_root} status` and commit them yourself.")


def descriptor_name(row: dict) -> str:
    return os.path.join(REPO_IA_SUBDIR, f"{descriptor_stem(row)}.json")


def descriptor_path(ctx, row: dict, must_exist: bool = False) -> str:
    path = os.path.join(ctx.repo_root, descriptor_name(row))
    if must_exist and not os.path.isfile(path):
        raise RuntimeError(f"no {descriptor_name(row)} in the checkout to correct")
    return path


def refresh_descriptor(ctx, row: dict) -> bool:
    """Rewrite a linked row's descriptor from its corrected metadata. True if it
    changed. Raises if the descriptor is missing — the row claims to be linked."""
    stem = descriptor_stem(row)
    path = descriptor_path(ctx, row, must_exist=True)
    with open(path, encoding="utf-8") as fh:
        descriptor = json.load(fh)
    updated = {**descriptor, **text_fields(row), "file": output_file(row)}
    if (row.get("ArchiveSize") or "").strip():
        updated["size"] = int(row["ArchiveSize"])
    if updated == descriptor:
        return False
    for k in sorted(updated):
        if updated[k] != descriptor.get(k):
            print(f"         site: {REPO_IA_SUBDIR}/{stem}.json {k}: "
                  f"{descriptor.get(k)!r} -> {updated[k]!r}")
    if not ctx.dry_run:
        write_json(path, updated)
    return True


def write_json(path: str, data: dict):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
