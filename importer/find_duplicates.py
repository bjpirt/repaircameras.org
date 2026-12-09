#!/usr/bin/env python3
"""
find_duplicates.py — find duplicate documents, and documents that contain or
overlap each other, across one or more trees of PDFs.

WHY THIS EXISTS
`FileID` (a byte hash) catches identical copies. The fingerprint pass in `scan`
catches a re-compressed copy of the same digitisation — but it hashes ONE page, so
it can only answer "is this whole document the same as that whole document", and
it gates on equal page counts. That misses the two cases that matter:

  * containment — a PDF that is several documents bound together (what the
    `multifile` state is for), or a short extract taken from a longer manual
  * overlap     — two manuals sharing a section, or the same exploded diagram
    reprinted across a make's parts lists

It also takes arbitrary paths, so you can triage a folder before importing it.

WHAT COUNTS AS THE SAME
The same *digitisation* — including at a different resolution, or re-compressed.
Two independent scans of the same manual are DIFFERENT documents here, which is
both the agreed rule and the only workable one: measured on this corpus, separate
scans of the same pages are unmatchable by pixels (d~20-31, i.e. noise) and by
OCR text (3-gram Jaccard ~0.00). Don't add OCR expecting it to bridge that.

HOW
Every page gets the same 64-bit dHash the rest of the pipeline uses, rendered at a
fixed low DPI — rendering at a fixed DPI is what makes the result independent of
the source resolution. Pages are then matched across documents, and matches are
assembled into *runs* (consecutive pages at a constant offset), which is what
turns page hits into a claim about documents.

Measured on this corpus: at d<=6, 253 of 505,481 cross-document page pairs match,
and 245 of those involve a near-blank page. Excluding degenerate pages is
therefore the whole trick; the threshold itself is not delicate.

USAGE
    uv run python find_duplicates.py raw-files
    uv run python find_duplicates.py raw-files/s3-upload ~/Downloads/new-dump
    uv run python find_duplicates.py raw-files --only nikon

The first run over ~131k pages takes a few hours of CPU (parallelised across
cores); results are cached per file in page-fingerprint-cache.json, so later runs
are near-instant. The cache is separate from fingerprint-cache.json — this tool
does not touch the sheet, the Pages/Fingerprint columns, or the existing pass.
"""

import argparse
import glob
import itertools
import json
import os
import subprocess
import sys
import tempfile
import time
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import process_library as pl  # noqa: E402

CACHE_PATH = os.path.join(pl.MANUALS_ROOT, "page-fingerprint-cache.json")
PFP_VERSION = 1          # bump when the signature definition changes


def find_pdfs(root):
    """Every *.pdf under root, recursively. Returns [] if root doesn't exist."""
    found = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if not d.startswith(".")]
        for name in filenames:
            if name.lower().endswith(".pdf") and not name.startswith("."):
                found.append(os.path.join(dirpath, name))
    return found

RENDER_DPI = 30          # fixed: this is what makes the hash resolution-independent
HASH_SIZE = 8            # 8x9 grid -> 64-bit dHash, same definition as process_library
PAGE_DIST = 6            # <= this Hamming distance = the same page
MIN_RUN = 5              # a shorter agreement isn't evidence of anything
MAX_GAP = 3              # pages a run may skip over before it's two runs
MAX_DOCS_PER_HASH = 10   # a page hash in more than this many documents is boilerplate
MIN_EXACT = 1            # identical pages a pair needs before it's worth comparing in full
INK_FLOOR = 0.002        # a page with less ink than this is blank; drop it
RENDER_TIMEOUT = 900     # per document, well under any batch timeout

# Deliberately not tighter: a re-render of the same digitisation at a different
# resolution lost 7% of its pages to distance drift, and equal page count plus 90%
# of pages agreeing at offset 0 is already overwhelming evidence — the measured
# false-positive rate at this page threshold is ~8 in 500,000 page pairs.
IDENTICAL_RATIO = 0.90
CONTAINS_RATIO = 0.90


# --------------------------------------------------------------------------- #
# Page signatures
# --------------------------------------------------------------------------- #

def _signature(png_path):
    """(dhash, ink) for one rendered page.

    The dHash is deliberately the same definition as pl._dhash_from_png — greyscale,
    resized to (HASH_SIZE+1, HASH_SIZE) with LANCZOS, each pixel compared to its
    right-hand neighbour. It's reimplemented here only so the image is opened once
    for both values; `--self-check` asserts the two agree.
    """
    from PIL import Image
    img = Image.open(png_path).convert("L")
    small = img.resize((HASH_SIZE + 1, HASH_SIZE), Image.LANCZOS)
    px = small.tobytes()                      # L mode: one byte per pixel
    bits = 0
    for r in range(HASH_SIZE):
        row = px[r * (HASH_SIZE + 1):(r + 1) * (HASH_SIZE + 1)]
        for c in range(HASH_SIZE):
            bits = (bits << 1) | (1 if row[c] < row[c + 1] else 0)
    ink_px = img.resize((64, 64)).tobytes()
    ink = sum(1 for v in ink_px if v < 200) / len(ink_px)
    return bits, ink


def hash_document(path, dpi=RENDER_DPI):
    """(hashes, inks) for every page. All pages in ONE pdftoppm call — spawning a
    process per page (as _page_dhash does for its single page) is what would make
    131k pages unaffordable."""
    with tempfile.TemporaryDirectory() as td:
        try:
            subprocess.run(["pdftoppm", "-png", "-r", str(dpi), path,
                            os.path.join(td, "p")],
                           check=True, capture_output=True, timeout=RENDER_TIMEOUT)
        except Exception:
            return None, None
        hashes, inks = [], []
        for f in sorted(glob.glob(os.path.join(td, "p-*.png"))):
            try:
                h, ink = _signature(f)
            except Exception:
                continue
            hashes.append(h)
            inks.append(round(ink, 4))
        return hashes, inks


def _worker(args):
    path, dpi = args
    hashes, inks = hash_document(path, dpi)
    return path, hashes, inks


# --------------------------------------------------------------------------- #
# Cache
# --------------------------------------------------------------------------- #

def load_cache():
    if os.path.exists(CACHE_PATH):
        try:
            return json.load(open(CACHE_PATH))
        except Exception:
            return {}
    return {}


def save_cache(cache):
    """Merge with whatever is on disk, then replace atomically.

    A full-corpus run takes hours, and you will want to run the tool on a smaller
    tree while it goes. Writing our in-memory view wholesale would silently throw
    away every entry the other process had banked since we loaded ours.
    """
    merged = load_cache()
    merged.update(cache)
    tmp = f"{CACHE_PATH}.{os.getpid()}.tmp"
    with open(tmp, "w") as fh:
        json.dump(merged, fh)
    os.replace(tmp, CACHE_PATH)


def cache_ok(ent, path, dpi):
    """Is this cached entry still usable?

    `signature_version` guards the hash *definition*: bump PFP_VERSION and every
    entry recomputes, rather than old and new hashes being silently compared
    against each other (which is how you get garbage matches).

    `render_dpi` is the DPI we rendered at, not anything measured from the file —
    pages within one PDF can each have their own size and scan resolution, and
    rendering at a fixed DPI is exactly what normalises that away. It's recorded
    so that changing --dpi invalidates the entries it would affect.

    The bare `v` / `dpi` keys are the same fields under their original names.
    """
    if not ent:
        return False
    version = ent.get("signature_version", ent.get("v"))
    render_dpi = ent.get("render_dpi", ent.get("dpi"))
    if version != PFP_VERSION or render_dpi != dpi:
        return False
    try:
        st = os.stat(path)
    except OSError:
        return False
    return ent.get("size") == st.st_size and ent.get("mtime") == int(st.st_mtime)


def signatures(paths, dpi, jobs, rehash):
    """path -> {"hashes": [...], "inks": [...]}, hashing whatever isn't cached."""
    cache = load_cache()
    todo = [p for p in paths if rehash or not cache_ok(cache.get(p), p, dpi)]
    if todo:
        print(f"hashing {len(todo)} document(s) with {jobs} worker(s); "
              f"{len(paths) - len(todo)} already cached", flush=True)
        done, t0 = 0, time.time()
        with ProcessPoolExecutor(max_workers=jobs) as pool:
            futs = {pool.submit(_worker, (p, dpi)): p for p in todo}
            for fut in as_completed(futs):
                path, hashes, inks = fut.result()
                done += 1
                if hashes is None:
                    print(f"  ! could not render {os.path.basename(path)}")
                else:
                    try:
                        st = os.stat(path)
                        cache[path] = {"signature_version": PFP_VERSION,
                                       "render_dpi": dpi,
                                       "size": st.st_size, "mtime": int(st.st_mtime),
                                       "hashes": hashes, "inks": inks}
                    except OSError:
                        pass
                # One line per document. A full run is hours long and individual
                # scans can take over a minute each, so anything coarser reads as
                # a hang. flush: redirecting to a file otherwise buffers every
                # sign of life until the run finishes.
                rate = done / max(time.time() - t0, 1e-9)
                left = (len(todo) - done) / rate if rate else 0
                print(f"  [{done:>{len(str(len(todo)))}}/{len(todo)}] "
                      f"{(len(hashes) if hashes else 0):>4}p  "
                      f"{rate * 60:5.1f}/min  ~{left / 60:>4.0f}m left  "
                      f"{os.path.basename(path)[:60]}", flush=True)
                # Saving is the expensive part (it re-reads and merges the whole
                # file), so it stays batched.
                if done % 25 == 0:
                    save_cache(cache)
        save_cache(cache)
    return {p: cache[p] for p in paths if p in cache and cache[p].get("hashes")}


# --------------------------------------------------------------------------- #
# Matching
# --------------------------------------------------------------------------- #

def build_index(sigs, max_docs_per_hash, ink_floor, thorough=False):
    """Drop degenerate pages, then index the rest by exact page hash.

    Two filters, frequency first. A hash that turns up in many documents is a
    blank page, a shared template cover, or a scanner artefact — all of which
    match everything and mean nothing. The ink floor is only a cheap pre-filter
    for pure white; it is deliberately NOT the main test, because scanned line
    drawings average out to very little ink at low DPI and a strict ink threshold
    throws away real content.

    The index is keyed on the WHOLE hash, so a lookup is a dict hit and two
    documents become candidates only if they share a page exactly. That sounds
    too strict for a fuzzy match, but discovery and verification are different
    jobs: this only has to nominate the pair, which is then compared page by page
    at the full distance threshold. Measured on this corpus, keying on the whole
    hash gives 405 candidate pairs where 16-bit LSH bands gave 453,566 — a
    thousandfold less work for the same findings, because the band scheme was
    nominating half of all possible document pairs.

    The risk is a pair sharing no page at distance 0 at all. The worst real case
    measured — a document re-rendered at a different resolution, where only 32 of
    137 pages survived byte-identical — still clears it with a wide margin.
    `thorough` additionally indexes each 32-bit half for pairs that might not.
    """
    freq = defaultdict(set)
    for path, s in sigs.items():
        for h in s["hashes"]:
            freq[h].add(path)
    common = {h for h, docs in freq.items() if len(docs) > max_docs_per_hash}

    index = defaultdict(set)
    kept = blank = boiler = 0
    for path, s in sigs.items():
        for h, ink in zip(s["hashes"], s["inks"]):
            if ink < ink_floor:
                blank += 1
                continue
            if h in common:
                boiler += 1
                continue
            kept += 1
            index[h].add(path)
            if thorough:
                index[("hi", h >> 32)].add(path)
                index[("lo", h & 0xFFFFFFFF)].add(path)
    return index, kept, blank, boiler, len(common)


def candidate_pairs(index):
    """Document pairs sharing at least one indexed page hash."""
    pairs = set()
    for docs in index.values():
        if len(docs) < 2:
            continue
        for a, b in itertools.combinations(sorted(docs), 2):
            pairs.add((a, b))
    return pairs


def match_pages(ha, hb, dist, hb_by_hash):
    """[(i, j)] — each page of A and the page of B it matches.

    Exact hits come from a dict, so the common case is one lookup per page
    instead of a scan of B. Only pages that miss fall back to the full scan, and
    a page at distance 0 is already the best possible match, so taking the dict
    hit costs no accuracy.
    """
    out = []
    for i, a in enumerate(ha):
        j = hb_by_hash.get(a)
        if j is not None:
            out.append((i, j))
            continue
        best, bestd = None, dist + 1
        for k, b in enumerate(hb):
            d = (a ^ b).bit_count()
            if d < bestd:
                best, bestd = k, d
        if best is not None:
            out.append((i, best))
    return out


def runs_from(matches, min_run, max_gap=MAX_GAP):
    """Group matches into runs of consecutive pages at a constant offset.

    The offset is what makes a run meaningful: pages 12..47 of A lining up with
    pages 1..36 of B is a document boundary. It also makes an isolated collision
    on a template page harmless, since one page can't form a run.

    Runs bridge gaps of up to `max_gap` pages. Without that, one noisy page
    fragments a run — measured on a document re-rendered at a different
    resolution, five pages out of 137 drifted past the distance threshold and
    split an obviously-identical pair into five runs, which then read as partial
    containment rather than a duplicate. The bridged pages are NOT counted as
    matched, so the ratio stays honest; only the reported range spans them.

    Returns (start, end, offset, matched) per run, page indexes 0-based.
    """
    by_off = defaultdict(list)
    for i, j in matches:
        by_off[j - i].append(i)
    runs = []
    for off, idxs in by_off.items():
        idxs.sort()
        start = prev = idxs[0]
        n = 1
        for i in idxs[1:] + [None]:
            if i is not None and i - prev <= max_gap + 1:
                prev, n = i, n + 1
                continue
            if n >= min_run:
                runs.append((start, prev, off, n))
            if i is not None:
                start = prev = i
                n = 1
    return sorted(runs, key=lambda r: r[0])


def pair_min_run(len_a, len_b, min_run=MIN_RUN):
    """The shortest run that counts for this pair. Normally `min_run`; but two
    documents of the same length shorter than that (a 3-page tech note) can only
    ever agree in a short run, so for them the whole document is the bar: every
    page, in order, or nothing (classify still wants >= IDENTICAL_RATIO of it)."""
    if len_a == len_b and 0 < len_a < min_run:
        return len_a
    return min_run


def classify(len_a, len_b, runs):
    """identical / contains / overlap, from how much of the SMALLER document is
    accounted for. Only actually-matched pages count."""
    covered = sum(m for _, _, _, m in runs)
    if not covered:
        return None, 0
    ratio = covered / min(len_a, len_b)
    if (len_a == len_b and ratio >= IDENTICAL_RATIO
            and any(off == 0 for _, _, off, _ in runs)):
        return "identical", ratio
    if ratio >= CONTAINS_RATIO:
        return "contains", ratio
    return "overlap", ratio


# --------------------------------------------------------------------------- #
# Report
# --------------------------------------------------------------------------- #

def rng(a, b):
    return f"page {a + 1}" if a == b else f"pages {a + 1}–{b + 1}"


def report(rels, sigs, root):
    def name(p):
        return os.path.relpath(p, root) if p.startswith(root) else p

    groups = defaultdict(list)
    for r in rels:
        groups[r["verdict"]].append(r)

    ident = groups.get("identical", [])
    if ident:
        # Transitive closure, so three copies of one document print as one group
        # rather than three pairs.
        parent = {}

        def find(x):
            parent.setdefault(x, x)
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        for r in ident:
            a, b = find(r["a"]), find(r["b"])
            if a != b:
                parent[a] = b
        clusters = defaultdict(list)
        for r in ident:
            for p in (r["a"], r["b"]):
                if p not in clusters[find(p)]:
                    clusters[find(p)].append(p)
        print(f"\n=== IDENTICAL — {len(clusters)} group(s) ===")
        for members in clusters.values():
            n = len(sigs[members[0]]["hashes"])
            print(f"\n  {n} pages, {len(members)} copies:")
            for p in sorted(members):
                print(f"    {name(p)}")

    cont = groups.get("contains", [])
    if cont:
        print(f"\n=== CONTAINED — {len(cont)} relationship(s) ===")
        for r in sorted(cont, key=lambda r: -r["ratio"]):
            small, big = (r["a"], r["b"]) if r["len_a"] <= r["len_b"] else (r["b"], r["a"])
            print(f"\n  {name(small)} ({min(r['len_a'], r['len_b'])} pages)")
            print(f"    is inside {name(big)} ({max(r['len_a'], r['len_b'])} pages)"
                  f"  [{r['ratio'] * 100:.0f}% of its pages]")
            for s, e, off, m in r["runs"]:
                print(f"      {rng(s, e)} of A  =  {rng(s + off, e + off)} of B"
                      + ("" if m == e - s + 1 else f"  ({m} of {e - s + 1} pages)"))

    over = groups.get("overlap", [])
    if over:
        print(f"\n=== OVERLAP — {len(over)} relationship(s) ===")
        for r in sorted(over, key=lambda r: -r["covered"]):
            print(f"\n  {name(r['a'])} ({r['len_a']} pages)")
            print(f"  {name(r['b'])} ({r['len_b']} pages)")
            print(f"    share {r['covered']} pages:")
            for s, e, off, m in r["runs"]:
                print(f"      {rng(s, e)} of A  =  {rng(s + off, e + off)} of B"
                      + ("" if m == e - s + 1 else f"  ({m} of {e - s + 1} pages)"))


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("trees", nargs="+", help="folders of PDFs to scan (recursive)")
    ap.add_argument("--dpi", type=int, default=RENDER_DPI,
                    help=f"render DPI for the page hash (default {RENDER_DPI}); "
                         "changing it invalidates the cache for those files")
    ap.add_argument("--distance", type=int, default=PAGE_DIST,
                    help=f"max Hamming distance for two pages to match "
                         f"(default {PAGE_DIST})")
    ap.add_argument("--min-run", type=int, default=MIN_RUN,
                    help=f"shortest run of consecutive pages to report "
                         f"(default {MIN_RUN}); two same-length documents shorter "
                         f"than this match only if every page does")
    ap.add_argument("--max-docs-per-hash", type=int, default=MAX_DOCS_PER_HASH,
                    help="a page hash in more documents than this is boilerplate "
                         f"and is ignored (default {MAX_DOCS_PER_HASH})")
    ap.add_argument("--ink-floor", type=float, default=INK_FLOOR,
                    help=f"pages with less ink than this are blank (default {INK_FLOOR})")
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 4) - 2),
                    help="parallel rendering workers")
    ap.add_argument("--only", help="only consider paths containing this substring")
    ap.add_argument("--limit", type=int, help="stop after this many documents")
    ap.add_argument("--json", metavar="PATH",
                    help="also write the relationships to a JSON file. The page "
                         "hashes are always cached; this persists the findings, "
                         "which otherwise live only in the terminal")
    ap.add_argument("--thorough", action="store_true",
                    help="also index each 32-bit half of the page hash, so a pair "
                         "sharing no byte-identical page can still be found. ~60x "
                         "more candidate pairs for a minute or so more work")
    ap.add_argument("--rehash", action="store_true", help="ignore the cache")
    ap.add_argument("--self-check", action="store_true",
                    help="verify this file's dHash matches process_library's")
    args = ap.parse_args()

    if not pl.fingerprint_available():
        print("needs poppler (pdftoppm) and Pillow — `brew install poppler`, `uv sync`")
        return 1

    paths = []
    for tree in args.trees:
        t = os.path.abspath(os.path.expanduser(tree))
        if not os.path.isdir(t):
            print(f"not a folder: {t}")
            return 1
        paths.extend(find_pdfs(t))
    if args.only:
        paths = [p for p in paths if args.only.lower() in p.lower()]
    paths = sorted(set(paths))
    if args.limit:
        paths = paths[:args.limit]
    if len(paths) < 2:
        print(f"found {len(paths)} PDF(s) — nothing to compare")
        return 0

    root = os.path.commonpath(paths) if len(paths) > 1 else os.path.dirname(paths[0])
    print(f"{len(paths)} PDFs under {root}")

    sigs = signatures(paths, args.dpi, args.jobs, args.rehash)
    if args.self_check:
        return self_check(sigs, args.dpi)
    total_pages = sum(len(s["hashes"]) for s in sigs.values())
    print(f"{len(sigs)} documents, {total_pages:,} pages hashed")

    index, kept, blank, boiler, ncommon = build_index(
        sigs, args.max_docs_per_hash, args.ink_floor, args.thorough)
    print(f"  {kept:,} pages indexed; excluded {blank:,} blank and {boiler:,} "
          f"boilerplate ({ncommon} hash(es) seen in >{args.max_docs_per_hash} documents)")

    pairs = candidate_pairs(index)
    print(f"  {len(pairs):,} candidate document pair(s) to compare in full", flush=True)

    # hash -> first page index, once per document rather than once per pair.
    by_hash = {p: {h: i for i, h in reversed(list(enumerate(s["hashes"])))}
               for p, s in sigs.items()}

    rels, screened = [], 0
    for a, b in pairs:
        ha, hb = sigs[a]["hashes"], sigs[b]["hashes"]
        # Screen before the full comparison: a pair with too few identical pages
        # can't reach MIN_RUN, and the full scan is the only expensive step left.
        if sum(1 for h in ha if h in by_hash[b]) < MIN_EXACT:
            screened += 1
            continue
        runs = runs_from(match_pages(ha, hb, args.distance, by_hash[b]),
                         pair_min_run(len(ha), len(hb), args.min_run))
        verdict, ratio = classify(len(ha), len(hb), runs)
        if not verdict:
            continue
        rels.append({"a": a, "b": b, "len_a": len(ha), "len_b": len(hb),
                     "runs": runs, "verdict": verdict, "ratio": ratio,
                     "covered": sum(m for _, _, _, m in runs)})

    if screened:
        print(f"  {screened:,} dropped with fewer than {MIN_EXACT} identical page(s)")
    if not rels:
        print("\nno duplicates, containment or overlap found.")
        return 0
    report(rels, sigs, root)
    counts = defaultdict(int)
    for r in rels:
        counts[r["verdict"]] += 1
    print("\n" + ", ".join(f"{v} {k}" for k, v in sorted(counts.items())))

    if args.json:
        # Page numbers are 1-based here, matching what the report prints — the
        # 0-based indexes are an internal detail and would be a trap in a file
        # someone reads later.
        out = [{"verdict": r["verdict"], "a": r["a"], "b": r["b"],
                "pages_a": r["len_a"], "pages_b": r["len_b"],
                "matched_pages": r["covered"], "ratio": round(r["ratio"], 4),
                "runs": [{"a_from": s + 1, "a_to": e + 1,
                          "b_from": s + off + 1, "b_to": e + off + 1,
                          "matched": m} for s, e, off, m in r["runs"]]}
               for r in sorted(rels, key=lambda r: (r["verdict"], -r["covered"]))]
        with open(args.json, "w") as fh:
            json.dump({"trees": args.trees, "documents": len(sigs),
                       "pages": total_pages, "distance": args.distance,
                       "min_run": args.min_run, "dpi": args.dpi,
                       "relationships": out}, fh, indent=2)
        print(f"wrote {len(out)} relationship(s) to {args.json}")
    return 0


def self_check(sigs, dpi):
    """Confirm _signature's dHash is identical to process_library's, so the two
    halves of the pipeline can never drift apart silently."""
    if dpi != pl.RENDER_DPI:
        print(f"self-check needs --dpi {pl.RENDER_DPI} (process_library's), got {dpi}")
        return 1
    path = sorted(sigs)[0]
    n = len(sigs[path]["hashes"])
    ours = sigs[path]["hashes"]
    bad = 0
    for page in (1, max(1, n // 2), n):
        theirs = pl._page_dhash(path, page)
        if theirs != ours[page - 1]:
            bad += 1
            print(f"  MISMATCH page {page}: {theirs} vs {ours[page - 1]}")
    print(f"self-check on {os.path.basename(path)}: "
          + ("all 3 sampled pages agree with process_library" if not bad
             else f"{bad} mismatch(es)"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
