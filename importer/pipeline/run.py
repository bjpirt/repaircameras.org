"""
The order `process` runs its stages in, and the Context they share.

Every stage picks its own rows by State (plus --only), so a run moves each row
as far as it can: a file uploaded this run is linked on the site in the same run.
IA takes an hour or more to list it, so the check after that only reports, and
later runs ask again.
"""

import argparse
import datetime as dt
import os
from collections import Counter
from dataclasses import dataclass, field

import process_library as pl

from . import archive, config, consistency, covers, replace, repo, site_records, upload
from .progress import Progress

# The columns --only searches, so one needle finds a row at any stage.
ONLY_COLUMNS = ("RawPath", "PublishedPath", "ArchiveId", "OutputPath")
PIPELINE_STATES = ("ready",) + pl.ON_ARCHIVE_STATES


@dataclass
class Context:
    args: argparse.Namespace
    rows: list
    repo_root: str
    progress: Progress
    today: str = field(default_factory=lambda: dt.date.today().isoformat())

    @property
    def dry_run(self) -> bool:
        return bool(getattr(self.args, "dry_run", False))

    def select(self, *states) -> list:
        """Rows in any of `states` that match --only."""
        needle = (getattr(self.args, "only", None) or "").lower()
        return [r for r in self.rows if r.get("State") in states
                and (not needle or needle in " ".join(r.get(c) or "" for c in ONLY_COLUMNS).lower())]

    def save(self):
        """Record progress now — every stage saves per row, so a crash or a Stop
        loses at most the row in hand."""
        if not self.dry_run:
            pl.save_library(self.rows)


def section(title: str):
    print(f"\n== {title} ==")


def run(args) -> int:
    progress = Progress(enabled=getattr(args, "status_lines", False))
    try:
        repo_root = config.repo_root(args.repo)
    except config.ConfigError as exc:
        print(f"process: {exc}")
        return 1
    if not repo_root:
        print("process: where is the repaircameras.org checkout? Set repo_path in "
              f"{config.CONFIG_PATH} or pass --repo.")
        return 1
    for needed in (covers.COVERS_SUBDIR, site_records.PRODUCTS_DIR):
        if not os.path.isdir(os.path.join(repo_root, needed)):
            print(f"process: {repo_root} doesn't look like the repaircameras.org checkout "
                  f"(no {needed}/)")
            return 1

    if args.pdfs and not args.covers:
        print("process: --pdfs goes with --covers")
        return 1
    if args.covers:
        # Alone, it reads the library and writes only pictures: no scan, no
        # backup, nothing sent to IA.
        if args.pdfs and not os.path.isdir(args.pdfs):
            print(f"process: no folder {args.pdfs}")
            return 1
        return 1 if covers.run(Context(args, pl.load_library(), repo_root, progress)) else 0

    if not args.replace_poor and (args.below_dpi or args.different_scan or args.originals):
        print("process: --below-dpi, --originals and --different-scan go with --replace-poor")
        return 1
    if args.originals and args.below_dpi:
        print("process: --originals goes by size and damage, not --below-dpi")
        return 1
    if args.different_scan and not args.only:
        print("process: --different-scan needs --only, to say which document")
        return 1

    if args.skip_upload and getattr(args, "no_upload", False):
        print("process: --skip-upload and --no-upload don't go together: --skip-upload "
              "stops after copy+tag, --no-upload does everything but upload")
        return 1
    if args.rederive and not args.only:
        print("process: --rederive needs --only, to say which items")
        return 1
    uses_ia = not args.skip_upload
    if uses_ia and not args.dry_run:
        ok, why = pl.ia_credentials_ok()
        if not ok:
            print(f"process: {why}")
            print("         (or pass --skip-upload to stop after copy+tag)")
            return 1

    if not args.dry_run and os.path.exists(pl.LIBRARY_PATH):
        print(f"process: library backed up to {pl.backup_library('process')}")

    if args.replace_poor:
        # A mode of its own: no scan, and no other row is touched.
        ctx = Context(args, pl.load_library(), repo_root, progress)
        failed = replace.run(ctx)
        progress.stage("done", "Finished")
        return failed

    if args.no_scan:
        pass
    elif args.dry_run:
        print("process: --dry-run — not scanning raw-files/")
    else:
        section("scan")
        pl.cmd_scan(argparse.Namespace(force_refresh=False, no_prune=False,
                                       no_fingerprint=args.no_fingerprint,
                                       settle_duplicates=False, dry_run=False,
                                       prefer=None), status=progress)

    ctx = Context(args, pl.load_library(), repo_root, progress)
    progress.stage("reconcile", "Checking staged files")
    reconcile(ctx)

    if uses_ia:
        if args.adopt:
            section("adopt — ready rows already on the Internet Archive")
            archive.adopt(ctx)
        section("correct — corrected rows → Internet Archive")
        archive.correct(ctx)
    section("upload — ready → uploaded")
    if getattr(args, "no_upload", False):
        print("upload: skipped (--no-upload): ready rows stay ready.")
    else:
        upload.run(ctx)
    if uses_ia:
        section("link — uploaded → processed")
        repo.link(ctx)
        section("check — published files IA hasn't listed yet")
        archive.check(ctx)
        if args.rederive:
            section("rederive — items without a thumbnail")
            archive.rederive_items(ctx)

    section("covers — published documents without one")
    covers.run(ctx)

    section("consistency — published rows, staged copies, pictures and products")
    consistency.report(ctx)

    progress.stage("done", "Finished")
    counts = Counter(r.get("State") for r in ctx.rows)
    print("\nprocess: now " + " · ".join(f"{counts[s]} {s}" for s in PIPELINE_STATES))
    if args.dry_run:
        print("         DRY RUN — nothing written, uploaded or sent.")
    return 0


def reconcile(ctx: Context):
    """Runs over EVERY frozen row, not just the ones about to be worked on: rows
    already uploaded aren't in any later work list, so a stale path on one of
    them would otherwise never be corrected."""
    changed, moved, failed = pl.reconcile_output_paths(ctx.rows, dry_run=ctx.dry_run)
    if changed or moved or failed:
        verb = "would correct" if ctx.dry_run else "corrected"
        print(f"process: {verb} {changed} stale OutputPath(s), "
              f"{'would move' if ctx.dry_run else 'moved'} {moved} staged file(s)"
              + (f", {failed} move(s) failed" if failed else ""))
    if changed:
        ctx.save()
