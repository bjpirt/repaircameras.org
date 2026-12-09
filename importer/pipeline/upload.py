"""
ready → uploaded: compress if needed, tag the PDF from the library, upload it.

Sources, in order of preference: the repo's published copy (already compressed),
else the file already staged at OutputPath, else the raw scan, put through
compression on the way — which stages the smaller of the compressed copy and the
cleaned original (compress_to). A raw scan never goes up without that step.

ArchiveId and ArchiveUploaded are saved the moment IA accepts a file, so a crash
never re-uploads it. Acceptance (Content-MD5 verified) is not indexing — that's
the check stage's job, an hour or more later.
"""

import os
import time

import clashes
import process_library as pl


def has_archive_id(row) -> bool:
    return bool((row.get("ArchiveId") or "").strip())


def candidates(ctx) -> list:
    """Ready rows not yet on IA. --force-upload re-pushes rows already on IA
    too — the only way to replace a file there, so it must reach every state
    past ready."""
    rows = [r for r in ctx.select("ready") if not has_archive_id(r)]
    if ctx.args.force_upload:
        rows += [r for r in ctx.select("ready") if has_archive_id(r)]
        rows += ctx.select(*pl.ON_ARCHIVE_STATES)
    return rows


def run(ctx):
    args, progress = ctx.args, ctx.progress
    repo_files = os.path.join(ctx.repo_root, pl.REPO_FILES_SUBDIR)
    todo = candidates(ctx)

    # Incomplete rows are held back BEFORE --limit: they'd otherwise eat slots and
    # quietly shrink the batch. Reported in full, since each needs a hand-fix.
    incomplete = []
    if not args.allow_incomplete:
        keep = []
        for row in todo:
            missing = [c for c in pl.required_for_process(row) if not (row.get(c) or "").strip()]
            (incomplete.append((row, missing)) if missing else keep.append(row))
        todo = keep
    # So are rows that would share a staged file or an IA item with another row
    # (clashes.py): uploading one would overwrite the other.
    clashing = [(row, clashes.clashes(row, ctx.rows)) for row in todo]
    clashing = [(row, why) for row, why in clashing if why]
    held = {row["FileID"] for row, _ in clashing}
    todo = [row for row in todo if row["FileID"] not in held]
    if args.limit:
        todo = todo[:args.limit]

    if clashing:
        print(f"upload: holding back {len(clashing)} row(s) whose file or IA item "
              "another row already has:")
        for row, why in clashing:
            label = (row.get("PublishedPath") or row.get("RawPath") or "").strip()
            print(f"           {label}\n             " + "\n             ".join(why))
        print("         Give each a New filename in the app.")
    if incomplete:
        print(f"upload: holding back {len(incomplete)} row(s) with incomplete metadata "
              "(not counted against --limit):")
        for row, missing in incomplete[:20]:
            label = (row.get("PublishedPath") or row.get("RawPath") or "").strip()
            print(f"           {label}\n             missing: {', '.join(missing)}")
        if len(incomplete) > 20:
            print(f"           …and {len(incomplete) - 20} more")
        print("         Fill those in the app, or pass --allow-incomplete.")
    if not todo:
        print("upload: nothing to upload.")
        return

    # A row with no published copy and nothing staged has to be compressed on the
    # way through. That costs minutes per file, so say so up front, and resolve
    # the compressor now rather than failing on the first such row.
    compress_exe, compress_opts = None, pl.compress_options(args)
    def has_compressed_copy(r):
        published = (r.get("PublishedPath") or "").strip()
        return ((published and os.path.isfile(os.path.join(repo_files, published)))
                or os.path.isfile(pl.resolve_output_path(r)))

    will_compress = [r for r in todo if not has_compressed_copy(r)]
    if will_compress and not args.no_compress:
        compress_exe, why = pl.find_pdfcompress()
        if not compress_exe and not ctx.dry_run:
            print(f"upload: {why}")
            print("         (or pass --no-compress to skip the rows that need it)")
            return
        print(f"upload: {len(will_compress)} row(s) have no compressed copy and will be "
              "compressed first —")
        print("         budget a few minutes each; they're staged under processed-files/, "
              "so a re-run picks up where this one stopped.")
        if compress_opts:
            print(f"         pdfcompress options: {' '.join(compress_opts)}")

    progress.stage("upload", "Uploading", len(todo))
    done = skipped = failed = uploaded = compressed = 0
    for n, row in enumerate(todo, 1):
        published = (row.get("PublishedPath") or "").strip()
        dst = pl.resolve_output_path(row)
        label = published or row.get("RawPath", "")
        progress.item(n, os.path.basename(dst or label), "preparing")
        if not dst:
            print(f"  skip  {label}\n        row has no OutputPath")
            skipped += 1
            continue

        raw_src = os.path.join(pl.INCOMING, (row.get("RawPath") or "").strip())
        repo_src = os.path.join(repo_files, published) if published else ""
        to_compress = None
        if repo_src and os.path.isfile(repo_src):
            src, origin = repo_src, published
        elif os.path.isfile(dst):
            # Linking deletes the repo's PDF, so for anything already on the site
            # the staged copy is the only source left (--force-upload needs it).
            src, origin = dst, os.path.relpath(dst, pl.MANUALS_ROOT) + " (already staged)"
        elif args.no_compress:
            print(f"  skip  {label}\n        needs compressing, and --no-compress was given")
            skipped += 1
            continue
        elif os.path.isfile(raw_src):
            src, origin = dst, f"{row.get('RawPath')} (raw — compressing)"
            to_compress = raw_src
        else:
            print(f"  skip  {label}\n        no published or staged copy, and the raw "
                  f"file is missing: {raw_src}")
            skipped += 1
            continue

        identifier = (row.get("ArchiveId") or "").strip() or pl.build_archive_id(row)
        print(f"  {'would tag' if ctx.dry_run else 'tag'}  {origin}")
        print(f"        -> {os.path.relpath(dst, pl.MANUALS_ROOT)}")
        print(f"        Title={row.get('Title')!r} Author={row.get('Author')!r}")
        if not args.skip_upload:
            note = "  (re-upload, --force-upload)" if has_archive_id(row) else ""
            print(f"        IA id: {identifier}{note}")
            if ctx.dry_run:
                for k, v in sorted(pl.build_ia_metadata(row).items()):
                    print(f"          {k}: {v}")
        if ctx.dry_run:
            done += 1
            continue

        if to_compress:
            progress.step("compressing")
            in_size = os.path.getsize(to_compress)
            started = time.time()
            try:
                out_size = pl.compress_to(compress_exe, to_compress, dst,
                                          compress_opts, verbose=args.verbose)
            except Exception as exc:                   # noqa: BLE001 — report, continue
                # Seen in the wild: an encrypted source, which pdfunite refuses to
                # merge. Nothing is written to dst, so a later run retries.
                print(f"        COMPRESSION FAILED after {time.time() - started:.0f}s: {exc}")
                failed += 1
                continue
            saved = (1 - out_size / in_size) * 100 if in_size else 0
            print(f"        staged {in_size:,} -> {out_size:,} bytes "
                  f"({saved:.1f}% smaller) in {time.time() - started:.0f}s")
            compressed += 1
            src = dst                                  # tag_pdf handles src == dst

        progress.step("tagging")
        try:
            pl.tag_pdf(src, dst, row)
        except Exception as exc:                       # noqa: BLE001 — report and continue
            print(f"        FAILED: {exc}")
            failed += 1
            continue
        done += 1
        if args.skip_upload:
            continue

        progress.step("waiting for IA capacity")
        if not pl.wait_for_ia_capacity(identifier):
            print("         stopping: IA is still rate-limiting us.")
            break
        progress.step("uploading")
        try:
            url = pl.upload_to_archive(dst, identifier, pl.build_ia_metadata(row))
        except Exception as exc:                       # noqa: BLE001 — report and continue
            print(f"        UPLOAD FAILED: {exc}")
            failed += 1
            # A spam flag is not retried and gets worse the more we push, so stop
            # uploading rather than collecting identical failures.
            if "appears to be spam" in str(exc).lower():
                print("\n         IA has flagged this account's upload rate as spam.")
                print("         Nothing more will be uploaded this run. Wait a while "
                      "(hours, not minutes) before retrying, and use --limit.")
                print("         Already-uploaded rows are recorded, so a re-run "
                      "resumes where this stopped.")
                break
            continue
        row["ArchiveId"] = identifier
        row["ArchiveUploaded"] = ctx.today
        row["ArchiveVerified"] = ""        # not indexed yet; the check stage fills it
        if row.get("State") == "ready":
            row["State"] = "uploaded"
        uploaded += 1
        print(f"        uploaded: {url}")
        ctx.save()        # per upload: a crash after this must not re-upload it

    verb = "would tag" if ctx.dry_run else "tagged"
    print(f"\nupload: {verb} {done} file(s), {compressed} compressed, {uploaded} uploaded, "
          f"{skipped} skipped, {failed} failed.")
    if args.skip_upload and done and not ctx.dry_run:
        print("         --skip-upload: nothing sent to the Internet Archive.")
