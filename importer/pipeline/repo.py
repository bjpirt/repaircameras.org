"""
uploaded → processed: put the Internet Archive copy on repaircameras.org.

The site builds its pages from library.json's published rows and the records in
the repo's data/ (lib/catalog.ts), so linking writes no page or descriptor. For
each uploaded row, straight after its upload, it:

  * takes the PDF's size as the upload recorded it. Without one (an adopted row)
    it checks the item holds the row's PDF (remote_pdf) and records its size
  * makes any product the row still proposes, "(Make, Model, type)", into a
    record (site_records.realise_proposals; normally done when it was confirmed)
  * checks every id in Products and RelatedProducts has a record in
    data/products/: one that doesn't would fail the site's build, so the row waits
  * sets RepoUpdated and State = processed

Its picture on the site is its cover, which the next stage makes (covers.py).

A correction needs nothing here: the site reads the corrected row itself.

A row on IA has one PDF in its item, named as its OutputPath's file: that's how it
was uploaded, and a correction that renames it updates both together. Where the
two disagree, remote_pdf refuses rather than assuming which file is ours.
"""

import os

import process_library as pl

from . import site_records


def document_id(row: dict) -> str:
    """The document's id on the site (its /files/ page and cover): the IA
    identifier without its prefix, so renaming the PDF never moves it. A row not
    yet on IA falls back to the name build_archive_id would give it."""
    identifier = (row.get("ArchiveId") or "").strip() or pl.build_archive_id(row)
    return identifier.removeprefix(pl.IA_ID_PREFIX)


def output_file(row: dict) -> str:
    """The name of the row's PDF: its OutputPath's file."""
    return os.path.basename(pl.strip_output_root(row.get("OutputPath")))


def original_pdfs(identifier: str) -> list:
    """The PDFs uploaded to the item. IA marks the files it derives from them
    "derivative"; ours are "original"."""
    from internetarchive import get_item

    return [f for f in get_item(identifier).files
            if str(f.get("name", "")).lower().endswith(".pdf")
            and f.get("source") == "original"]


def remote_pdf(identifier: str, row: dict) -> dict:
    """Our PDF in the item's own listing: the one named as OutputPath's file.
    Anything else means the row and the item disagree, which correcting the
    row puts right (rename.py), so say so rather than guess."""
    originals = original_pdfs(identifier)
    want = output_file(row)
    remote = next((f for f in originals if f.get("name") == want), None)
    if remote is None:
        raise RuntimeError(f"{identifier} has no {want!r} (it has "
                           f"{[f.get('name') for f in originals]}): correct the row to rename "
                           "its PDF after the item")
    return remote


def link(ctx):
    todo = ctx.select("uploaded")
    if not todo:
        print("link: nothing uploaded and waiting to be linked.")
        return
    repo_root = ctx.repo_root
    ctx.progress.stage("link", "Linking on the site", len(todo))
    done = failed = 0
    unlisted, missing_runs, undated = [], {}, []

    for n, row in enumerate(todo, 1):
        identifier = (row.get("ArchiveId") or "").strip()
        stem = document_id(row)
        ctx.progress.item(n, stem)
        try:
            size = int(row.get("ArchiveSize") or 0) or int(
                remote_pdf(identifier, row).get("size") or 0)
            # Checked before any record is written, so a row that waits leaves
            # nothing behind.
            created = site_records.realise_proposals(repo_root, dict(row), dry_run=True)
            missing = site_records.missing_products(repo_root, row)
            if missing:
                raise RuntimeError(f"{', '.join(missing)} listed, with no record in "
                                   f"{site_records.PRODUCTS_DIR}/: add it, or correct the row")
            print(f"  {'would link' if ctx.dry_run else 'link'}  {stem}  "
                  f"({output_file(row)}, {size} bytes)")
            for path in created:
                print(f"        + {path}   (new record)")
            products = [e if isinstance(e, str) else site_records.format_entry(e)
                        for e in site_records.parse_entries(row.get("Products"))]
            related = site_records.product_ids(row, "RelatedProducts")
            # An issue reaches the site through its series; without the series'
            # record or an issue month it appears nowhere, so say so.
            issue = pl.publication_fields(row)
            if issue:
                pub_id = issue.get("publication")
                placed = " ".join(x for x in (issue.get("date"), issue.get("issue")) if x)
                print(f"        · issue of {pub_id}{f' ({placed})' if placed else ''}")
                if pub_id and not site_records.has_series(repo_root, pub_id):
                    missing_runs.setdefault(pub_id, []).append(stem)
                    print(f"        ! no {site_records.SERIES_DIR}/{pub_id}.md")
                if not (row.get("IssueMonth") or "").strip():
                    undated.append(stem)
                    print("        ! no IssueMonth, so the site can't place it in its run")
            elif products:
                print(f"        · listed on {', '.join(products)}"
                      + (f"; related to {', '.join(related)}" if related else ""))
            elif site_records.is_library(row):
                print("        · in the Library (about no product)"
                      + (f"; related to {', '.join(related)}" if related else ""))
            else:
                unlisted.append(stem)
                print("        ! no Products: no product page lists it")
            if ctx.dry_run:
                done += 1
                continue

            site_records.realise_proposals(repo_root, row)
            row["ArchiveSize"] = str(size)
            row["RepoUpdated"] = ctx.today
            row["State"] = "processed"
            done += 1
            ctx.save()
        except Exception as exc:             # noqa: BLE001 — report and continue
            print(f"        FAILED: {exc}")
            failed += 1

    verb = "would link" if ctx.dry_run else "linked"
    print(f"\nlink: {verb} {done}, {failed} failed.")
    if missing_runs:
        print(f"         {len(missing_runs)} series have issues but no record in "
              f"{site_records.SERIES_DIR}/:")
        for pub_id, stems in missing_runs.items():
            print(f"           {pub_id}.md  ({len(stems)} issue(s) waiting on it)")
    if undated:
        print(f"         {len(undated)} issue(s) have no IssueMonth and won't appear in "
              "their run: correct each in the app (Reopen, set the IssueDate, Save) and re-run:")
        for stem in undated:
            print(f"           - {stem}")
    if unlisted:
        print(f"         {len(unlisted)} file(s) list no product, so only their own "
              "/files/ page shows them. Correct each row's Products:")
        for stem in unlisted:
            print(f"           - {stem}")
    if done and not ctx.dry_run:
        print("         New records and library.json are left uncommitted: review with "
              f"`git -C {repo_root} status` and commit them yourself.")
