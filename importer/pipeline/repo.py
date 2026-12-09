"""
archived → processed: point the repaircameras.org site at the Internet Archive copy.

For each archived row: write site/_data/ia/<stem>.json + .jpg (IA's thumbnail),
delete site/files/<PublishedPath>, move `relatedFiles: <make>/<stem>` to
`relatedArchives: <stem>` on every page, and link it from its camera or lens
page (site_pages.py). Changes are left uncommitted in the checkout for review.

refresh_descriptor() is the correction path: a processed row corrected to fix its
metadata gets its descriptor's title/description (and issue fields) rewritten.
"""

import json
import os
import re

import process_library as pl

# Where the repo keeps its IA-hosted file descriptors (see site/_data/ia.js).
# Keyed by the bare filename stem — flatter than relatedFiles' <make>/<stem>.
REPO_IA_SUBDIR = os.path.join("site", "_data", "ia")
# One descriptor per publication (hand-written site copy). We only check that the
# run an issue claims to belong to exists.
REPO_PUBLICATIONS_SUBDIR = os.path.join("site", "_data", "publications")
IA_THUMB_URL = "https://archive.org/download/{id}/" + pl.IA_THUMB


def descriptor_stem(row: dict) -> str:
    """The descriptor's key. A never-published row falls back to OutputPath — the
    same fallback build_archive_id uses, which keeps the stem matching the id."""
    key_src = (row.get("PublishedPath") or "").strip() or pl.strip_output_root(row.get("OutputPath"))
    return re.sub(r"\.pdf$", "", os.path.basename(key_src or ""), flags=re.I)


def text_fields(row: dict) -> dict:
    """The descriptor fields that come from the row's metadata (not from IA)."""
    fields = {"title": (row.get("Title") or "").strip(),
              "description": (row.get("Description") or "").strip()}
    # An issue of a journal carries the fields that place it in its run.
    fields.update(pl.publication_fields(row))
    return fields


def remote_pdf(identifier: str, row: dict) -> dict:
    """Our PDF in the item's own listing. Named from OutputPath at upload, which
    may since have changed — so the listing is the truth. IA marks derived
    files as "derivative"; ours is the "original"."""
    from internetarchive import get_item

    originals = [f for f in get_item(identifier).files
                 if str(f.get("name", "")).lower().endswith(".pdf")
                 and f.get("source") == "original"]
    want = os.path.basename(pl.strip_output_root(row.get("OutputPath")))
    remote = next((f for f in originals if f.get("name") == want), None)
    if remote is None and len(originals) == 1:
        remote = originals[0]               # renamed since upload; trust the item
    if remote is None:
        raise RuntimeError(f"can't tell which file on {identifier} is ours — expected "
                           f"{want!r}, found {[f.get('name') for f in originals]}")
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
        published = (row.get("PublishedPath") or "").strip()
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
            # Only a published file has a repo PDF to remove and a relatedFiles
            # reference to rewrite.
            pdf_path = os.path.join(repo_root, pl.REPO_FILES_SUBDIR, published) if published else ""
            pages = []
            if published:
                make = os.path.dirname(published)
                file_key = f"{make}/{stem}" if make else stem
                for page in site_pages.item_pages(repo_root):
                    with open(page, encoding="utf-8") as fh:
                        text = fh.read()
                    new_text, changed = site_pages.convert_page_reference(text, file_key, stem)
                    if changed:
                        pages.append((page, new_text))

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
            if not published:
                print("        · never published — no PDF in the repo to remove")
            elif os.path.isfile(pdf_path):
                print(f"        - {pl.REPO_FILES_SUBDIR}/{published}")
            else:
                print(f"        · {pl.REPO_FILES_SUBDIR}/{published} already gone")
            for page, _ in pages:
                print(f"        ~ {os.path.relpath(page, repo_root)}  "
                      "(relatedFiles -> relatedArchives)")
            # Nothing points at this document yet (no relatedFiles entry to
            # convert), so work out which camera/lens pages should.
            page_actions = []
            if not pages:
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
            for page, new_text in pages:
                with open(page, "w", encoding="utf-8") as fh:
                    fh.write(new_text)
            site_pages.write_actions(page_actions)
            if pdf_path and os.path.isfile(pdf_path):
                os.remove(pdf_path)

            # Only once every repo write above has succeeded.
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
    updated = {**descriptor, **text_fields(row)}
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
