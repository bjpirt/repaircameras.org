"""
ready → uploaded: compress if needed, tag the PDF from the library, upload it.

Sources, in order of preference: the file already staged at OutputPath, else the
raw scan, put through compression on the way — which stages the compressed copy only if it's under 80% of the
cleaned original's size, else that original (compress_to). A raw scan never goes up without that step.

ArchiveId and ArchiveUploaded are saved the moment IA accepts a file, so a crash
never re-uploads it, with ArchiveSize, as IA has checked it got those exact bytes
(Content-MD5). So the link stage needn't wait for IA to list the file, an hour or
more later; the check stage follows that up.
"""

import contextlib
import io
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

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
        print("         Give each a different Filename in the app.")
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

    # A row with nothing staged has to be compressed on the way through. That costs
    # minutes per file, so say so up front, and resolve the compressor now rather
    # than failing on the first such row.
    compress_exe, compress_opts = None, pl.compress_options(args)
    will_compress = [r for r in todo if not os.path.isfile(pl.resolve_output_path(r))]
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
    plans = [_plan(row, args) for row in todo]
    # While one file uploads, the next is compressed and tagged (one worker, one
    # file ahead). --verbose lets pdfcompress print straight to the terminal, which
    # would interleave with the uploads, so it prepares each file only when its
    # turn comes; so does a dry run, which prepares nothing.
    ahead = not (ctx.dry_run or args.verbose)
    preparing = _Preparer(compress_exe, compress_opts, args.verbose, ahead)
    counts = {"done": 0, "skipped": 0, "failed": 0, "uploaded": 0, "compressed": 0}
    try:
        for n, (row, plan) in enumerate(zip(todo, plans), 1):
            if _upload_one(ctx, n, row, plan, plans, preparing, counts) == "stop":
                break
    except BaseException:
        preparing.abandon()
        raise
    leftover = preparing.close()
    for plan, prepared in leftover:
        # Prepared ahead for a row this run won't upload (it stopped early): the
        # staged copy is kept, so the next run uploads it without compressing.
        print(f"  kept  {os.path.relpath(plan['dst'], pl.MANUALS_ROOT)}"
              " (prepared ahead; uploads next run)")
        _print_prepared(prepared)
        counts["compressed"] += prepared.compressed
        counts["failed"] += bool(prepared.error)
    done, skipped, failed = counts["done"], counts["skipped"], counts["failed"]
    uploaded, compressed = counts["uploaded"], counts["compressed"]

    verb = "would tag" if ctx.dry_run else "tagged"
    print(f"\nupload: {verb} {done} file(s), {compressed} compressed, {uploaded} uploaded, "
          f"{skipped} skipped, {failed} failed.")
    if args.skip_upload and done and not ctx.dry_run:
        print("         --skip-upload: nothing sent to the Internet Archive.")


# -- one row -----------------------------------------------------------------------

def _plan(row, args) -> dict:
    """What uploading `row` takes: where its file is staged, and the raw scan to
    compress first when nothing is staged yet; or why it's skipped."""
    published = (row.get("PublishedPath") or "").strip()
    dst = pl.resolve_output_path(row)
    plan = {"dst": dst, "label": published or row.get("RawPath", ""), "to_compress": None}
    if not dst:
        return {**plan, "skip": "row has no OutputPath"}
    raw_src = os.path.join(pl.INCOMING, (row.get("RawPath") or "").strip())
    if os.path.isfile(dst):
        origin = os.path.relpath(dst, pl.MANUALS_ROOT) + " (already staged)"
    elif args.no_compress:
        return {**plan, "skip": "needs compressing, and --no-compress was given"}
    elif os.path.isfile(raw_src):
        origin, plan["to_compress"] = f"{row.get('RawPath')} (raw — compressing)", raw_src
    else:
        return {**plan, "skip": f"no staged copy, and the raw file is missing: {raw_src}"}
    return {**plan, "origin": origin, "row": row}


def _upload_one(ctx, n, row, plan, plans, preparing, counts):
    """Tag (compressing first if need be) and upload one row. Returns "stop" when
    the run must end here."""
    args, progress = ctx.args, ctx.progress
    dst, label = plan["dst"], plan["label"]
    progress.item(n, os.path.basename(dst or label), "preparing")
    if "skip" in plan:
        print(f"  skip  {label}\n        {plan['skip']}")
        counts["skipped"] += 1
        return None

    identifier = (row.get("ArchiveId") or "").strip() or pl.build_archive_id(row)
    print(f"  {'would tag' if ctx.dry_run else 'tag'}  {plan['origin']}")
    print(f"        -> {os.path.relpath(dst, pl.MANUALS_ROOT)}")
    print(f"        Title={row.get('Title')!r} Author={row.get('Author')!r}")
    if not args.skip_upload:
        note = "  (re-upload, --force-upload)" if has_archive_id(row) else ""
        print(f"        IA id: {identifier}{note}")
        if ctx.dry_run:
            for k, v in sorted(pl.build_ia_metadata(row).items()):
                print(f"          {k}: {v}")
    if ctx.dry_run:
        counts["done"] += 1
        return None

    preparing.start(plan)
    if not preparing.ready(plan):
        progress.step("compressing" if plan["to_compress"] else "tagging")
    prepared = preparing.result(plan)
    # The next file starts compressing now, while this one goes up.
    upcoming = next((p for p in plans[n:] if "skip" not in p), None)
    if upcoming:
        preparing.start(upcoming)
        if preparing.ahead and upcoming["to_compress"] and not preparing.ready(upcoming):
            progress.ahead(f"compressing next: {os.path.basename(upcoming['dst'])}")
    _print_prepared(prepared)
    counts["compressed"] += prepared.compressed
    if prepared.error:
        counts["failed"] += 1
        return None
    counts["done"] += 1
    if args.skip_upload:
        return None

    _still_ahead(progress, preparing, upcoming)
    progress.step("waiting for IA capacity")
    if not pl.wait_for_ia_capacity(identifier):
        print("         stopping: IA is still rate-limiting us.")
        return "stop"
    _still_ahead(progress, preparing, upcoming)
    progress.step("uploading")
    try:
        url = pl.upload_to_archive(dst, identifier, pl.build_ia_metadata(row))
    except Exception as exc:                       # noqa: BLE001 — report and continue
        print(f"        UPLOAD FAILED: {exc}")
        counts["failed"] += 1
        # A spam flag is not retried and gets worse the more we push, so stop
        # uploading rather than collecting identical failures.
        if "appears to be spam" in str(exc).lower():
            print("\n         IA has flagged this account's upload rate as spam.")
            print("         Nothing more will be uploaded this run. Wait a while "
                  "(hours, not minutes) before retrying, and use --limit.")
            print("         Already-uploaded rows are recorded, so a re-run "
                  "resumes where this stopped.")
            return "stop"
        return None
    row["ArchiveId"] = identifier
    row["ArchiveUploaded"] = ctx.today
    row["ArchiveSize"] = str(os.path.getsize(dst))
    row["ArchiveVerified"] = ""        # not indexed yet; the check stage fills it
    if row.get("State") == "ready":
        row["State"] = "uploaded"
    counts["uploaded"] += 1
    print(f"        uploaded: {url}")
    ctx.save()        # per upload: a crash after this must not re-upload it
    return None


def _still_ahead(progress, preparing, upcoming):
    """Drop "compressing next" from the progress line once that file is done.
    Only the main thread prints status lines, so it's checked at each step."""
    if upcoming and preparing.ready(upcoming):
        progress.ahead("", emit=False)


# -- preparing a file: compress if needed, then tag ---------------------------------

class Prepared:
    """What preparing one file did: the lines it printed, whether it compressed,
    and the error that stopped it (None when the file is ready to upload)."""

    def __init__(self):
        self.output, self.compressed, self.error = "", 0, None


def _prepare(plan, compress_exe, compress_opts, verbose) -> Prepared:
    """Compress the raw scan to the staged path if there's none yet, then tag the
    staged file. Never raises: a failure is in the result, and leaves nothing at
    the staged path that a later run would mistake for a finished file."""
    done = Prepared()
    dst, src, row = plan["dst"], plan["dst"], plan["row"]
    if plan["to_compress"]:
        in_size = os.path.getsize(plan["to_compress"])
        started = time.time()
        try:
            out_size = pl.compress_to(compress_exe, plan["to_compress"], dst,
                                      compress_opts, verbose=verbose)
        except Exception as exc:                   # noqa: BLE001 — report, continue
            # Seen in the wild: an encrypted source, which pdfunite refuses to
            # merge. Nothing is written to dst, so a later run retries.
            print(f"        COMPRESSION FAILED after {time.time() - started:.0f}s: {exc}")
            done.error = exc
            return done
        saved = (1 - out_size / in_size) * 100 if in_size else 0
        print(f"        staged {in_size:,} -> {out_size:,} bytes "
              f"({saved:.1f}% smaller) in {time.time() - started:.0f}s")
        done.compressed = 1
    try:
        pl.tag_pdf(src, dst, row)                  # tag_pdf handles src == dst
    except Exception as exc:                       # noqa: BLE001 — report and continue
        print(f"        FAILED: {exc}")
        done.error = exc
    return done


def _print_prepared(prepared):
    if prepared.output:
        sys.stdout.write(prepared.output)


class _Preparer:
    """Prepares files on one background thread, at most one file ahead of the
    upload, so compressing the next file overlaps uploading this one. Each
    file's printed lines are held back and printed in order by the main thread,
    so the report reads as if it were done one file at a time. With `ahead`
    False a file is prepared only when its result is asked for."""

    def __init__(self, compress_exe, compress_opts, verbose, ahead=True):
        self.args = (compress_exe, compress_opts, verbose)
        self.ahead = ahead
        self.pending = {}                      # id(plan) -> (plan, future)
        self.pool = ThreadPoolExecutor(max_workers=1) if ahead else None
        self.captured = _ThreadOutput.install() if ahead else None

    def _run(self, plan) -> Prepared:
        with self.captured.capture() as out:
            prepared = _prepare(plan, *self.args)
        prepared.output = out.getvalue()
        return prepared

    def start(self, plan):
        if id(plan) in self.pending or not self.ahead:
            return
        self.pending[id(plan)] = (plan, self.pool.submit(self._run, plan))

    def ready(self, plan) -> bool:
        entry = self.pending.get(id(plan))
        return bool(entry and entry[1].done())

    def result(self, plan) -> Prepared:
        if not self.ahead:
            return _prepare(plan, *self.args)       # prints as it goes
        return self.pending.pop(id(plan))[1].result()

    def abandon(self):
        """Stop without waiting (Ctrl-C, a crash). A compression in progress
        writes to a temp directory, so dropping it leaves nothing half-made."""
        if self.ahead:
            self.pool.shutdown(wait=False, cancel_futures=True)
            self.captured.uninstall()
            self.pending.clear()

    def close(self) -> list:
        """Wait for anything still being prepared (a compression stopped halfway
        would be wasted) and return it as (plan, Prepared) pairs."""
        if not self.ahead:
            return []
        try:
            if self.pending:
                print("upload: finishing the file being prepared…")
            left = [(plan, future.result()) for plan, future in self.pending.values()]
            self.pending.clear()
            return left
        finally:
            self.pool.shutdown(wait=True)
            self.captured.uninstall()


class _ThreadOutput:
    """Stands in for sys.stdout while files are prepared in the background: what a
    capturing thread prints goes to its own buffer, everything else straight
    through. (contextlib.redirect_stdout swaps the one global sys.stdout, so it
    would swallow the main thread's report too.)"""

    def __init__(self, real):
        self.real, self.buffers = real, {}

    @classmethod
    def install(cls):
        proxy = cls(sys.stdout)
        sys.stdout = proxy
        return proxy

    def uninstall(self):
        if sys.stdout is self:
            sys.stdout = self.real

    @contextlib.contextmanager
    def capture(self):
        out = io.StringIO()
        self.buffers[threading.get_ident()] = out
        try:
            yield out
        finally:
            self.buffers.pop(threading.get_ident(), None)

    def write(self, text):
        return self.buffers.get(threading.get_ident(), self.real).write(text)

    def flush(self):
        self.real.flush()

    def __getattr__(self, name):
        return getattr(self.real, name)
