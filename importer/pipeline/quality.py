"""
How sharp a PDF's scanned pages are, and whether two PDFs are the same scan.

Used by `process --replace-poor` (replace.py) to find published copies much
coarser than the raw files they came from, or damaged by compressing. Resolution comes from poppler's image
list, so nothing is rendered: a page is as sharp as the finest images that cover
half of it. A page no image covers is drawn (real text and lines), which has no
resolution to lose, however coarse a picture or background it also has.
"""

import io
import os
import re
import statistics
import subprocess

TIMEOUT = 120           # seconds for one poppler call
SAMPLE_PAGES = 8        # a document's first pages say how it was made
COVERS_A_PAGE = 0.5     # the share of a page its images must cover to be a scan
POINTS = 72             # to the inch: the unit of a PDF's page size

# Thumbnails for telling whether two pages show the same thing
THUMB = (48, 64)
SAME_PAGE = 0.9         # correlation: the same scan gives 0.95 or more, another under 0.6
SAME_SHAPE = 0.05       # how far apart two pages' proportions may be
INK = 128               # darker than this is ink, when trimming a page's margins

# Losing text: the original has this many characters a page, and the copy under this share
SEARCHABLE = 50
TEXT_KEPT = 0.5


class Unreadable(Exception):
    pass


def _poppler(*command, text=True):
    try:
        done = subprocess.run(command, capture_output=True, timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        raise Unreadable(f"{command[0]} took over {TIMEOUT}s") from None
    if done.returncode != 0:
        why = done.stderr.decode("utf-8", "replace").strip().split("\n")[-1]
        raise Unreadable(why or f"{command[0]} failed")
    return done.stdout.decode("utf-8", "replace") if text else done.stdout


def _page_sizes(pdf: str, last: int):
    """(page count, {page: (width, height) in inches}) for the first `last` pages."""
    count, sizes = 0, {}
    for line in _poppler("pdfinfo", "-f", "1", "-l", str(last), pdf).splitlines():
        words = line.split()
        if line.startswith("Pages:"):
            count = int(words[1])
        elif line.startswith("Page ") and words[2] == "size:":
            sizes[int(words[1])] = (float(words[3]) / POINTS, float(words[5]) / POINTS)
    return count, sizes


def page_dpi(images, area: float):
    """The resolution of a page of `area` square inches with these (dpi, square
    inches) images, or None if they don't cover it (a drawn page)."""
    covered = 0.0
    for dpi, size in sorted(images, reverse=True):
        covered += size
        if covered >= area * COVERS_A_PAGE:
            return dpi
    return None


def measure(pdf: str) -> dict:
    """{"pages", "dpi", "width"} from the first pages: the median resolution, and
    the median pixels along a page's longer side (which, unlike dpi, compares PDFs
    whose pages are different sizes). Both are None when most pages are drawn."""
    count, sizes = _page_sizes(pdf, SAMPLE_PAGES)
    images = {page: [] for page in sizes}
    for line in _poppler("pdfimages", "-list", "-l", str(SAMPLE_PAGES), pdf).splitlines()[2:]:
        f = line.split()
        # page num type width height color comp bpc enc interp object ID x-ppi y-ppi …
        # An inline image has "[inline]" for its object and ID, one column fewer
        at = 11 if "[inline]" in f else 12
        if len(f) <= at + 1 or f[2] == "smask" or int(f[0]) not in images:
            continue
        x, y = float(f[at]), float(f[at + 1])
        if x > 0 and y > 0:
            images[int(f[0])].append((min(x, y), int(f[3]) / x * int(f[4]) / y))
    scanned = []
    for page, (w, h) in sizes.items():
        dpi = page_dpi(images[page], w * h)
        if dpi:
            scanned.append((dpi, dpi * max(w, h)))
    if len(scanned) * 2 <= len(sizes):
        return {"pages": count, "dpi": None, "width": None}
    return {"pages": count, "dpi": round(statistics.median(d for d, _ in scanned)),
            "width": round(statistics.median(w for _, w in scanned))}


def sharper(better: dict, than: dict, ratio: float) -> bool:
    """Whether `better` has at least `ratio` times the pixels of `than`, or is drawn."""
    if than["width"] is None:
        return False
    return better["width"] is None or better["width"] >= than["width"] * ratio


def _thumbnail(pdf: str, page: int):
    """(the page's proportions, a small grey copy of it)"""
    from PIL import Image

    data = _poppler("pdftoppm", "-f", str(page), "-l", str(page), "-gray", "-scale-to", "600",
                    pdf, text=False)
    with Image.open(io.BytesIO(data)) as image:
        return image.width / image.height, list(image.resize(THUMB, Image.BOX).tobytes())


def _trimmed(pdf: str, page: int):
    """A small grey copy of what's printed on a page, without its margins."""
    from PIL import Image

    data = _poppler("pdftoppm", "-f", str(page), "-l", str(page), "-gray", "-scale-to", "600",
                    pdf, text=False)
    with Image.open(io.BytesIO(data)) as image:
        ink = image.point(lambda v: 255 if v < INK else 0).getbbox()
        return list(image.crop(ink).resize(THUMB, Image.BOX).tobytes())


def _correlation(a, b) -> float:
    try:
        return statistics.correlation(a, b)
    except statistics.StatisticsError:          # a blank page has nothing to compare
        return 1.0 if max(abs(x - y) for x, y in zip(a, b)) < 40 else 0.0


def difference(one: str, other: str, pages: int, other_pages: int) -> str:
    """Why two PDFs aren't copies of one scan, or "" when they seem to be: the
    same number of pages, and three spread through it that look alike."""
    if pages != other_pages:
        return f"{pages} pages published, {other_pages} in the original"
    for page in sorted({max(1, round(pages * share)) for share in (0.1, 0.45, 0.8)}):
        (shape, a), (other_shape, b) = _thumbnail(one, page), _thumbnail(other, page)
        if abs(shape / other_shape - 1) > SAME_SHAPE:
            return f"page {page} is a different shape"
        if _correlation(a, b) < SAME_PAGE:
            return f"page {page} looks different"
    return ""


# -- damage done by compressing -----------------------------------------------------

def _shapes(pdf: str) -> list:
    """Each page's proportions, as it's shown."""
    sizes, turned = [], []
    for line in _poppler("pdfinfo", "-f", "1", "-l", "99999", pdf).splitlines():
        if found := re.match(r"Page\s+\d+ size:\s+([\d.]+) x ([\d.]+)", line):
            sizes.append((float(found[1]), float(found[2])))
        elif found := re.match(r"Page\s+\d+ rot:\s+(\d+)", line):
            turned.append(int(found[1]) % 180 != 0)
    return [h / w if turn else w / h for (w, h), turn in zip(sizes, turned)]


def complaint(pdf: str) -> str:
    """The first thing poppler finds wrong with a PDF, or "". The Internet Archive makes
    the same check, and refuses one that has anything."""
    try:
        done = subprocess.run(["pdftotext", pdf, os.devnull], capture_output=True, timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        raise Unreadable(f"pdftotext took over {TIMEOUT}s") from None
    return done.stderr.decode("utf-8", "replace").strip().split("\n")[0]


def _letters(pdf: str) -> int:
    return len("".join(_poppler("pdftotext", pdf, "-").split()))


def _shuffled(pages: int) -> list:
    """The order pdfCompress once put a document's pages in, by sorting their
    names as text: 1 to 10, then 100."""
    return sorted(range(1, pages + 1), key=lambda n: f"{n:02d}.")


def damage(copy: str, original: str) -> dict:
    """What compressing did to a copy: {"faults": [...], "different": why it isn't a
    copy of this original after all, or ""}."""
    shapes, wanted = _shapes(copy), _shapes(original)
    if len(shapes) != len(wanted):
        return {"faults": [], "different":
                f"{len(shapes)} pages published, {len(wanted)} in the original"}
    pages = len(shapes)

    def alike(page, other):
        return (_correlation(_thumbnail(copy, page)[1], _thumbnail(original, other)[1]) >= SAME_PAGE
                or _correlation(_trimmed(copy, page), _trimmed(original, other)) >= SAME_PAGE)

    faults, different = [], ""
    sample = sorted({max(1, round(pages * share)) for share in (0.1, 0.45, 0.8)})
    unlike = [page for page in sample if not alike(page, page)]
    if unlike:
        order = _shuffled(pages)
        if pages >= 100 and all(alike(page, order[page - 1]) for page in sample):
            faults.append("pages out of order")
        else:
            different = f"page {unlike[0]} looks different"
    # A shuffled copy's pages can't be matched up by number
    if not faults and any(abs(a / b - 1) > SAME_SHAPE for a, b in zip(shapes, wanted)):
        faults.append("pages the wrong shape")
    letters = _letters(original)
    if letters >= SEARCHABLE * pages and _letters(copy) < letters * TEXT_KEPT:
        faults.append("text lost")
    return {"faults": faults, "different": different}
