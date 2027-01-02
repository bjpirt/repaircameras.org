#!/usr/bin/env python3
"""
process_library.py — build and maintain the camera-manual library (library.json).

Phased workflow (see --help):

  run 1   scan      Find PDFs anywhere under raw-files/ that aren't in the sheet yet,
                    add a row for each, IDENTIFY the key columns, and DERIVE the
                    Title / Author / Description / Keywords / OutputPath from
                    them. State = "new". (You then review/correct by hand and
                    set the row to "ready".)

  run 2   process   Moves every row as far as it can go (see pipeline/): scans,
                    then ready -> uploaded (compress, tag, upload to IA) ->
                    processed (the repaircameras.org site links to it).

Design notes:
  * library.json is the source of truth. Each file is keyed by FileID, a short
    SHA-256 of the raw bytes, so rows survive renames/moves and duplicates collapse.
  * Derivation is REACTIVE, not a one-shot pass. The derived columns are pure
    functions of the key columns, so every scan recomputes them: correct a
    row's Products by hand and the Author/Keywords/OutputPath follow on the next
    run. There is no separate "enrich" step; scan does it.
  * The State column is what decides ownership. Only "new" rows are touched;
    move a row to "ready" and scan leaves every one of its columns alone from
    then on. That is how you keep a hand-written Description or Keyword set.
  * `scan` is safe to re-run: it appends new files, fills BLANK key cells from the filename,
    and never overwrites anything you've typed in a key column. Use
    `scan --force-refresh` to re-identify the key columns on still-"new" rows
    (e.g. after improving the make/model taxonomy).
  * `scan` also reconciles: if you delete a file from incoming/, its row is
    dropped from the sheet (unless it's already on the Internet Archive — that
    row is the ledger of an archived file, so it's kept and flagged). Use --no-prune to
    preview what would be dropped without removing anything.
  * identify_make_model() is the ONLY piece that depends on the repaircameras.org
    taxonomy. It's isolated so it can be swapped without touching anything else.
"""

import argparse
import datetime as dt
import hashlib
import time
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata

import course_lessons
import vocabularies
from library_store import LibraryStore

# --------------------------------------------------------------------------- #
# Configuration
# --------------------------------------------------------------------------- #

MANUALS_ROOT = os.path.dirname(os.path.abspath(__file__))
# The importer lives in importer/ of the repaircameras.org repo; the PDFs (60+ GB,
# gitignored) sit at the repo root beside it.
REPO_ROOT = os.path.dirname(MANUALS_ROOT)
INCOMING = os.path.join(REPO_ROOT, "raw-files")
PROCESSED = os.path.join(REPO_ROOT, "processed-files")
# OutputPath is stored RELATIVE to PROCESSED — "cameras/manuals/Nikon/x.pdf", not
# "processed-files/cameras/...". Earlier versions baked the root in; these are the
# prefixes stripped off on load so old sheets self-heal.
LEGACY_OUTPUT_ROOTS = ("processed-files", "processed")
# PublishedPath is where a row's PDF sat under the site's retired site/files/ before
# it moved to IA. Every such row is processed; the column is kept as a record.
# The site knows a document by its identifier without the prefix
# (pipeline/repo.py document_id).
# The library: one JSON file, the source of truth. See library_store.py for the
# format and for how concurrent writers are kept from undoing each other.
LIBRARY_PATH = os.path.join(MANUALS_ROOT, "library.json")
BACKUP_DIR = os.path.join(MANUALS_ROOT, "library-backups")

COLUMNS = [
    # identity — script-managed, but kept at the front because they're how you
    # tell one row from another at a glance
    "FileID", "RawPath",
    "State",
    # Tick this (yes) on any row whose derived columns you want rebuilt, then run
    # `recompute`. It exists because State is a coarse switch: moving a row to
    # "ready" freezes every column at once, which is what protects a hand-written
    # Description — but it also means an improvement to build_title() can never
    # reach the 548 frozen rows. This is the per-row opt-in that unfreezes one.
    # `recompute` clears the tick once it has acted, so a ticked cell always means
    # "still to do" rather than "done once, long ago".
    "Recompute",
    # key columns — identified in run 1, you correct
    "DocType",
    # which publication or course a document belongs to (SPT Journal, Camera
    # Craftsman, National Camera…) — blank for most. DocType says what it is
    # (article, issue, lesson), Series whose it is.
    "Series",
    "Source",
    "IssueDate",
    # National Camera course lessons only (course_lessons.py): which lesson, which
    # part of it, and what it's about — the three things that tell 45 make-less
    # course files apart.
    "Lesson", "LessonPart", "LessonTitle",
    # The products the document covers ("nikon/f2, nikon/f2as"), the headline
    # first, and those it's useful for without covering them (a motor drive's
    # bodies). Ids of records in data/products/<make>/<model>.md, or proposals
    # "(Make, Model, product-type)" made into records when the row is made ready.
    # The headline is what the document is about: its make, model and type are
    # read from it (row_product), never stored (pipeline/site_records.py).
    "Products", "RelatedProducts",
    # content you review and edit
    "Title", "Author", "Description",
    "NewFilename",
    # who wrote it, when the generated Author is wrong or blank — a guide or article
    # by a named person (AstroBaby, Dan Mitchell). Like NewFilename, a value here
    # wins over derivation and is never overwritten; blank means "generate it".
    "AuthorOverride",
    # The same say-so for the Title and Description, when the generated wording
    # doesn't fit the document ("(Russian)", "updates to…"). The filename follows
    # the title, so a TitleOverride renames the file too (auto_filename), unless
    # NewFilename says otherwise.
    "TitleOverride", "DescriptionOverride",
    # --- script-owned tail, shaded grey ---------------------------------- #
    "Keywords", "OutputPath",
    # An issue of a journal: the month that places it in its run ("1972-05", or
    # "1975" for an annual index) and its label within the year ("May-June").
    # Derived from IssueDate; the site reads them as they are.
    "IssueMonth", "IssueLabel",
    # already live on repaircameras.org: the site-relative path of the published
    # copy, or blank if this file has never been published. Set by
    # backfill_from_lookup.py; non-blank means "don't re-publish, this is a reprocess".
    "PublishedPath",
    # written by `process` the moment an Internet Archive upload succeeds. Non-blank
    # ArchiveId is what makes re-runs skip a row instead of uploading it twice;
    # ArchiveUploaded is the date, so a stuck item's wait can be reported.
    # ArchiveVerified is the date `process` saw IA list the file (indexing takes
    # an hour or more); blank on a published row means not yet. ArchiveThumbnail is
    # history: the date IA's own thumbnail was seen, when linking waited for it.
    # State says where a row is; these dates are the record of when, and what a
    # corrected row is returned to once process has sent it (pipeline/archive.py).
    "ArchiveId", "ArchiveUploaded", "ArchiveVerified", "ArchiveThumbnail",
    # bytes of our PDF in the item, as IA lists it; set when the row is linked
    # and when a correction renames the file. The PDF's name is OutputPath's.
    "ArchiveSize",
    # date `process` swapped the repo's own PDF for an IA link entry: ArchiveId
    # says the file is on the Archive, RepoUpdated says the site points at it.
    "RepoUpdated",
    # perceptual fingerprint (used for content-dedup)
    "Pages", "Fingerprint",
    # FileIDs of rows this one probably duplicates (same make + model, similar
    # page count). Suggestions only, recomputed by scan for new/guessed rows and
    # settled by hand in the library app's compare page. See duplicates.py.
    "DuplicateOf",
    # free text, last so it doesn't push the script-owned block around
    "Notes",
]
IDENTIFIED_KEY_COLUMNS = ["DocType", "Series", "Source", "IssueDate", "Lesson", "LessonPart",
                          "LessonTitle", "Products", "RelatedProducts"]

# Controlled vocabularies (the browser app offers these as dropdowns).
# new -> guessed -> ready -> uploaded -> processed is the path through
# the pipeline; `process` moves rows from ready on (pipeline/):
#   uploaded   — IA accepted the file (ArchiveId). The same run links it on the
#                site, unless something holds it back (a product with no record)
#   processed  — the site points at the IA copy. The published ledger.
#   corrected  — one of those two, edited in the app since (Reopen → Save).
#                `process` sends the changed metadata to IA (the site reads the
#                row itself) and returns it to where its dates say it was.
# Those three are ON_ARCHIVE_STATES: their metadata is on IA, so nothing
# re-derives them, scan and prune leave them alone, and the app edits them only
# as a correction. Only `process` sets uploaded/processed.
#   withdrawn  — on IA but kept off the site: a processed row replaced by a
#                better copy (Notes say which). Set and undone only with the app's
#                Withdraw / Restore. process never selects it; like the three above
#                it's never pruned and keeps its IA identifier, so no other row
#                can take it. The site shows only processed and corrected rows,
#                so withdrawing takes it off the site at the next build.
# The rest are sidings: a row parked in one is never picked up, since scan only
# touches "new" and process only acts on "ready" onwards.
#   guessed    — Claude has identified it (`identify`); you review it in the app
#                and confirm it to "ready". Derived columns still follow edits,
#                but scan never re-identifies its key columns.
#   later      — parked to come back to. Treated like guessed (derived, never
#                re-identified) so it's still live when you return, but identify
#                won't pick it up and it drops out of a "guessed" review queue.
#   error      — something is wrong with the file or the row
#   out-of-scope — a fine file that isn't a repair document: an owner's /
#                instruction manual, a brochure, a price list. Not published.
#   duplicate  — the same document is already covered by another row
#   multifile  — this PDF is several documents bound together. The original stays
#                on disk (so the row isn't pruned) and the pieces are ingested as
#                their own files from a separate folder under raw-files/, each
#                getting its own FileID and a single clean DocType.
STATES = ["new", "guessed", "later", "ready", "uploaded", "processed",
          "corrected", "withdrawn", "error", "out-of-scope", "duplicate", "multifile"]
CORRECTED = "corrected"
WITHDRAWN = "withdrawn"
ON_ARCHIVE_STATES = ("uploaded", "processed", CORRECTED)
# Rows with an item on IA, whether or not the site shows it
HAS_ARCHIVE_ITEM_STATES = ON_ARCHIVE_STATES + (WITHDRAWN,)
# The Recompute tick. Blank means no, so the dropdown only has to offer the two
# words; anything a person might plausibly type for "yes" is accepted on read
# (see recompute_ticked) rather than silently ignored.
# The states whose derived columns scan recomputes on every run. "guessed" and
# "later" are here so an edit to a key column still reaches Title/OutputPath —
# but NOT in the identifying condition, so Claude's values are never re-identified over.
DERIVED_STATES = ("new", "guessed", "later")
RECOMPUTE_VALUES = ["yes", "no"]
RECOMPUTE_TRUE = {"yes", "y", "true", "1", "x", "✓", "✔", "tick", "ticked"}
# What kind of equipment a document is about — one value per thing a repairer
# would look for, and the top level of the output path (build_output_path). The
# three camera types are separate values rather than a flag because of that path:
# it's what keeps a digital body's documents out of the film tree.
# identify_product_type() never returns digital-cameras: no filename signal separates
# it reliably, and those rules are tuned for precision, so it's hand-set.
# Accessories carry their OWN name as Model (MD-3, SB-600) and the bodies they fit
# in RelatedProducts — Model = the body made titles and filenames collide with the
# body's own manual.
PRODUCT_TYPES = [p["slug"] for p in vocabularies.PRODUCT_TYPES]
SOURCES = ["official", "third-party"]
CATEGORIES = ["manuals", "articles", "publications"]

# --------------------------------------------------------------------------- #
# Taxonomy: document types and series (taxonomy/doc-types.json, data/series/)
# --------------------------------------------------------------------------- #

# Every derivation table below is keyed by a *document key*: the DocType, or for
# a document in a series that lists its DocType, "<series>-<doctype>"
# ("spt-journal-article"). A DocType + Series pair the series doesn't list is a
# document with no series. The key is internal, except that it names a National
# Camera guide or article in its filename (…-national-camera-guide.pdf).

_SERIES = {s["slug"]: s for s in vocabularies.SERIES}
_DOC_TYPE = {d["slug"]: d for d in vocabularies.DOC_TYPES}
# The series a document can belong to, and how each is written for people.
SERIES = list(_SERIES)
# The doc types some series lists (issue, article, lesson…): only these can have
# a Series, since doc_key ignores one on any other doc type.
SERIES_DOC_TYPES = sorted({dt for s in _SERIES.values() for dt in s["docTypes"]})
SERIES_DISPLAY = {slug: s["title"] for slug, s in _SERIES.items()}


def series_key(doctype: str, series: str) -> str:
    """The document key for a DocType in a Series (blank for none)."""
    if doctype in _SERIES.get(series, {}).get("docTypes", []):
        return f"{series}-{doctype}"
    return doctype


def doc_key(row: dict) -> str:
    """The row's document key. A lesson is the National Camera course's whatever
    Series says — the course is the only one there is."""
    dt = (row.get("DocType") or "").strip()
    series = (row.get("Series") or "").strip()
    if dt == course_lessons.DOCTYPE:
        series = course_lessons.SERIES
    return series_key(dt, series)


# Each series document key -> (DocType, Series).
SERIES_DOCS = {series_key(dt, slug): (dt, slug)
               for slug, s in _SERIES.items() for dt in s["docTypes"]}


def split_doc_key(key: str):
    """(DocType, Series) for a document key."""
    return SERIES_DOCS.get(key, (key, ""))


# What DocType says: what the document *is*, whoever published it — the vocabulary
# the app and identify offer. (slug, display, keywords, requires_issue_date): the
# keywords are the identifying rules' that name the DocType alone.
ISSUE_DOC_TYPES = [slug for slug, d in _DOC_TYPE.items() if d.get("issue")]
DOC_TYPES = [(slug, d["display"],
              [kw for r in vocabularies.DOC_TYPE_IDENTIFICATION["rules"]
               if r["docType"] == slug and not r.get("series") and not r.get("author")
               for kw in r.get("keywords", [])],
              slug in ISSUE_DOC_TYPES)
             for slug, d in _DOC_TYPE.items()]
# Display names for document keys: the DocType's, or for a series document the
# series' title and the DocType's ("National Camera Guide").
DOC_DISPLAY = {**{slug: d["display"] for slug, d in _DOC_TYPE.items()},
               **{key: f"{SERIES_DISPLAY[series]} {_DOC_TYPE[dt]['display']}"
                  for key, (dt, series) in SERIES_DOCS.items()}}

# How documents are identified from their filenames and folders:
# taxonomy/doc-type-identification.json, first match wins, whose notes say why the
# rules are in their order. A rule matches on a keyword in the filename or a
# fragment of the path, and may name the document's author too (Rick Oleson's
# notes, ProSeal's kits). SPT Journal issues and SPT Service Notes aren't in it:
# identify_doc_key() recognises them ahead of it.
DOC_IDENTIFY_RULES = vocabularies.DOC_TYPE_IDENTIFICATION["rules"]

# Authors whose documents of a kind are titled their own way: (DocType, author)
# -> {"label", "named"}, so a service-notes row by Rick Oleson is "Nikon F Service
# Note" and a ProSeal kit's is "ProSeal Canon Canonet Light Seal Installation
# Guide" (named: the author leads). The author is the row's AuthorOverride,
# matched exactly.
AUTHOR_TITLES = {(slug, author): how for slug, d in _DOC_TYPE.items()
                 for author, how in d.get("authorTitles", {}).items()}

_PERIODICAL_DOCS = {key: (dt, _SERIES[series]) for key, (dt, series) in SERIES_DOCS.items()
                    if _SERIES[series]["kind"] == "periodical"}
# document key -> coarse Category (manuals/articles): a course's own category for
# the DocType, else the DocType's. A periodical's documents are "publications"
# (doctype_to_category).
_DOC_CATEGORY = {slug: d["category"] for slug, d in _DOC_TYPE.items() if d.get("category")}
CATEGORY_MAP = {**_DOC_CATEGORY,
                **{key: _SERIES[series].get("categories", {}).get(dt) or _DOC_CATEGORY[dt]
                   for key, (dt, series) in SERIES_DOCS.items()
                   if key not in _PERIODICAL_DOCS
                   and (dt in _DOC_CATEGORY or dt in _SERIES[series].get("categories", {}))}}
# periodical document key -> its folder under publications/. Two series may share
# a folder: SPT Service Notes sits with the SPT Journal, because its filenames lead
# with the issue date, so the two runs sort together.
PUBLICATION_TITLE = {key: s["importer"]["folder"] for key, (_dt, s) in _PERIODICAL_DOCS.items()}
# The issue keys — a whole number of the periodical. Everything else in
# PUBLICATION_TITLE is an article *inside* one. This is the split the titles,
# descriptions and filenames hang off, and it's the DocType that decides it:
# earlier this keyed off whether IssueDate was set, which got it wrong for the
# two dated issues that also name the camera they cover.
PUBLICATION_ISSUE_TYPES = {key for key, (dt, _s) in _PERIODICAL_DOCS.items()
                           if dt in ISSUE_DOC_TYPES}
# publication key -> (name, slug, prose) of its series. Keyed by document key
# because two series can share one folder and must never be titled the same. An
# issue is named by its series slug and described in the series' prose, which
# carries its own article word ("of the SPT Journal" but "of SPT Service Notes");
# an article by its folder and the series' plain name.
PUBLICATION_SERIES = {
    key: ((s["title"], s["slug"], s["importer"]["issueProse"])
          if key in PUBLICATION_ISSUE_TYPES
          else (s["title"], s["importer"]["folder"], s["title"]))
    for key, (_dt, s) in _PERIODICAL_DOCS.items()}


def publication_series(row: dict):
    """(name, slug, prose) for the row's series."""
    return PUBLICATION_SERIES.get(doc_key(row), ("", "", ""))


# An article about a camera is titled for it, followed by its series' suffix. The
# suffix is deliberately shorter than the display name ("SPT Article", not "SPT
# Journal Article") because that is the convention the hand-written titles already
# use — so regenerating a published row reproduces what is there instead of
# rewriting 60-odd of them. Its description names the journal in prose ("Camera
# Craftsman Magazine article on the Minox B"), longer than the Author column's
# "Camera Craftsman", again matching the imported descriptions.
_ARTICLES = {key: s["importer"] for key, (_dt, s) in _PERIODICAL_DOCS.items()
             if key not in PUBLICATION_ISSUE_TYPES}
PUBLICATION_ARTICLE_SUFFIX = {key: imp["articleTitleSuffix"] for key, imp in _ARTICLES.items()
                              if imp.get("articleTitleSuffix")}
PUBLICATION_PROSE = {key: imp["articleProse"] for key, imp in _ARTICLES.items()
                     if imp.get("articleProse")}

# --------------------------------------------------------------------------- #
# Identifying helpers
# --------------------------------------------------------------------------- #

# Letters that don't decompose into base + combining mark under NFKD, so
# unicodedata can't strip them down to ASCII on its own.
DEACCENT_EXTRA = str.maketrans({
    "ß": "ss", "ẞ": "ss", "ø": "o", "Ø": "o", "æ": "ae", "Æ": "ae",
    "œ": "oe", "Œ": "oe", "đ": "d", "Đ": "d", "ð": "d", "Ð": "d",
    "ł": "l", "Ł": "l", "þ": "th", "Þ": "th",
})


def deaccent(s: str) -> str:
    """Fold accented Latin letters onto their base letter: Voigtländer ->
    Voigtlander. Without this the accent is not a letter to the [^a-z0-9]
    filters below, so it becomes a separator and you get `Voigtl-nder`."""
    decomposed = unicodedata.normalize("NFKD", (s or "").translate(DEACCENT_EXTRA))
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", deaccent(s).lower()).strip("-")


def identify_doctype(name: str, path: str = ""):
    """(DocType, Series, requires_issue_date) identified from a filename and,
    when given, the file's path."""
    key, needs_date = identify_doc_key(name, path)
    return (*split_doc_key(key), needs_date)


def identify_rule(name: str, path: str = ""):
    """The first doc-type-identification rule with a keyword in the filename or a
    path fragment in `path`, or None."""
    n, p = norm(name), norm(path)
    for rule in DOC_IDENTIFY_RULES:
        if any(norm(kw) in n for kw in rule.get("keywords", ())):
            return rule
        if p and any(norm(frag) in p for frag in rule.get("paths", ())):
            return rule
    return None


def identify_author(name: str, path: str = "") -> str:
    """The author a filename and path identify (a rule's `author`), or ""."""
    return (identify_rule(name, path) or {}).get("author", "")


def identify_doc_key(name: str, path: str = ""):
    """Return (document key, requires_issue_date) by the first matching rule in
    priority order (see DOC_IDENTIFY_RULES)."""
    n = norm(name)
    # SPT files come in three kinds, settled here rather than by the keyword
    # table: "spt" alone would be claimed by spt-article, "servicenotes" alone
    # by service-manual, and a whole journal issue is marked by carrying an
    # issue date instead of a camera — which is not a word a keyword can match.
    # Both require SPT as a *token*, so another publisher's service notes and
    # anything merely containing the letters are left alone.
    if "spt" in n.split("-"):
        if "servicenotes" in n.replace("-", ""):
            return series_key("issue", "spt-service-notes"), True
        if identify_issue_date(name):
            return series_key("issue", "spt-journal"), True
    rule = identify_rule(name, path)
    if rule is None:
        return "", False
    return (series_key(rule["docType"], rule.get("series", "")),
            rule["docType"] in ISSUE_DOC_TYPES)


MONTH_NAMES = ["January", "February", "March", "April", "May", "June",
               "July", "August", "September", "October", "November", "December"]
# Accept the full name and the usual abbreviations, mapping both back onto the
# full name so IssueDate is spelled one way whatever the filename did.
_MONTH_LOOKUP = {m.lower(): m for m in MONTH_NAMES}
_MONTH_LOOKUP.update({m[:3].lower(): m for m in MONTH_NAMES})
_MONTH_LOOKUP["sept"] = "September"
# Longest-first, so "september" is tried before "sep" would claim its first
# three letters and leave "tember" to fail the rest of the pattern.
_MONTH_ALT = "|".join(sorted(_MONTH_LOOKUP, key=len, reverse=True))
# Keyed by every alias the regex can match ("jan", "sept", "january"), not just
# the full names, since that's what comes back out of a group.
_MONTH_NUM = {alias: MONTH_NAMES.index(full) + 1
              for alias, full in _MONTH_LOOKUP.items()}

# Separators are *optional* throughout: these filenames run the parts together
# ("JanFeb1970", "SeptemberOctober1972", "MarApril1970") as often as they
# separate them. The year must not be followed by another digit or by "s", or
# "SPT-Canon-F1-1970s" reads as a 1970 issue.
ISSUE_DATE_RE = re.compile(
    rf"({_MONTH_ALT})[-_ ]*(?:({_MONTH_ALT})[-_ ]*)?((?:19|20)\d{{2}})(?![\ds])", re.I)
# Year on its own, for an annual index with no month in its name.
YEAR_ONLY_RE = re.compile(r"(?:^|[^\d])((?:19|20)\d{2})(?![\ds])")

# IssueDate holds the whole range, numerically, with the months run together:
# "1975-0910" is the September-October 1975 number. The column sorts
# chronologically and the second month stays available as data.
#
# The months are *concatenated* rather than separated because every obvious
# separator is either ambiguous or unusable. "1975-09-10" reads as 10 September
# to anything that knows ISO 8601. EDTF (ISO 8601-2) writes the interval
# "1975-09/1975-10", and "/" cannot go in a filename. "|" is reserved on
# Windows and illegal in an Internet Archive identifier, which is built from
# the filename stem. And "_" — like every other non-alphanumeric — is collapsed
# to "-" by normalise_filename() anyway, landing back on the ambiguous form.
# A four-digit group can't be an ISO date part, so it reads unambiguously.
#
# Two-digit groups are still accepted when reading ("1975-09-10", "1975-09"),
# so sheets written before this migrate on load rather than being rejected.
ISSUE_STORED_RE = re.compile(r"^((?:19|20)\d{2})((?:-\d{2,4})*)$")


def identify_issue_date(name: str, year_only_ok: bool = False) -> str:
    """"SPT-ServiceNotes-SeptOct1970.pdf" -> "1970-0910".

    A month is normally required rather than just a year, because plenty of
    filenames carry a year that isn't an issue number — a model, a decade.
    `year_only_ok` lifts that for rows already known to be a whole issue of a
    periodical, where a bare year is an annual index rather than a coincidence.
    """
    stem = os.path.splitext(name or "")[0]
    m = ISSUE_DATE_RE.search(stem)
    if m:
        months = [_MONTH_NUM[m.group(1).lower()]]
        if m.group(2):
            months.append(_MONTH_NUM[m.group(2).lower()])
        return f"{m.group(3)}-" + "".join(f"{n:02d}" for n in months)
    if year_only_ok:
        y = YEAR_ONLY_RE.search(stem)
        if y:
            return y.group(1)
    return ""


def parse_issue_date(issue: str):
    """IssueDate -> (year, [month numbers]), or ("", []) if it isn't a date.

    Accepts the stored numeric form and the human form the column held before
    it went numeric ("September-October 1975"), so a sheet that's part-way
    through the migration still renders correctly.
    """
    issue = (issue or "").strip()
    m = ISSUE_STORED_RE.match(issue)
    if m:
        # A group is either one month ("09", the legacy shape) or a run of them
        # ("0910", the stored shape) — split every group into 2-digit pairs.
        months = [int(g[i:i + 2]) for g in m.group(2).split("-") if g
                  for i in range(0, len(g) - 1, 2)]
        return m.group(1), [x for x in months if 1 <= x <= 12]
    y = re.search(r"\b((?:19|20)\d{2})\b", issue)
    if not y:
        return "", []
    months = [_MONTH_NUM[x.lower()] for x in re.findall(rf"\b({_MONTH_ALT})\b", issue, re.I)]
    return y.group(1), months


def issue_slug(issue: str) -> str:
    """The canonical stored form, "1975-0910", whatever the cell holds. This is
    what `load_library` normalises the column to, so a row written with the old
    human text ("September-October 1975") or the old "1975-09-10" migrates."""
    year, months = parse_issue_date(issue)
    if not year:
        return sanitize_component(issue or "")
    return f"{year}-" + "".join(f"{m:02d}" for m in months) if months else year


def issue_name_slug(issue: str) -> str:
    """The readable half of an issue filename: "january-february-1975".

    Spelling the months out is how the Internet Archive names multi-month
    issues of a serial (sim_journal-of-aircraft_september-october-1966), and
    it's unambiguous in a way no numeric range is. It can't sort, which is why
    the filename also carries issue_date_iso() as a prefix — the two halves do
    different jobs. Blank for an annual index, which has no months to name.
    """
    year, months = parse_issue_date(issue)
    return norm(issue_phrase(issue)) if year and months else ""


def issue_months(issue: str) -> str:
    """"1975-0910" -> "September-October": the issue's place within its year,
    with the year left off. Blank for an annual index, which has no months to
    name, and for anything undated."""
    year, months = parse_issue_date(issue)
    if not year or not months:
        return ""
    return "-".join(MONTH_NAMES[n - 1] for n in months)


def issue_display(issue: str) -> str:
    """"1975-0910" -> "1975, September-October" — year first, so titles sort
    chronologically as plain text wherever they're listed."""
    year, _months = parse_issue_date(issue)
    if not year:
        return (issue or "").strip()
    names = issue_months(issue)
    return f"{year}, {names}" if names else year


def issue_phrase(issue: str) -> str:
    """The same date as ordinary prose for a description: "September-October
    1975". An annual index has no month, so it's just the year."""
    year, _months = parse_issue_date(issue)
    if not year:
        return (issue or "").strip()
    names = issue_months(issue)
    return f"{names} {year}" if names else year


def issue_date_iso(issue: str) -> str:
    """IssueDate rendered for the Internet Archive's `date` field, which wants
    something machine-readable: "1975-0910" -> "1975-09", the month the issue
    opens with. Also the sortable prefix of an issue's filename. Returns "" if
    there's no year, so the caller can fall back."""
    year, months = parse_issue_date(issue)
    if not year:
        return ""
    return f"{year}-{months[0]:02d}" if months else year


def doctype_to_category(slug: str) -> str:
    if slug in PUBLICATION_TITLE:
        return "publications"
    return CATEGORY_MAP.get(slug, "")


def identify_source(slug: str) -> str:
    cat = doctype_to_category(slug)
    if cat == "manuals":
        return "official"
    if cat in ("articles", "publications"):
        return "third-party"
    return ""


# Filename signals for identify_product_type(): (product type, compiled regex over the
# lower-cased name with separators turned into "-"), tried in order, the first match
# winning — taxonomy/product-type-identification.json, whose notes say why the more
# specific words come first.
PRODUCT_TYPE_HINTS = [(r["productType"], re.compile(r["pattern"]))
                      for r in vocabularies.PRODUCT_TYPE_IDENTIFICATION["rules"]]
PRODUCT_TYPE_FALLBACK = vocabularies.PRODUCT_TYPE_IDENTIFICATION["fallback"]


def identify_product_type(name: str) -> str:
    n = re.sub(r"[\s_]+", "-", name.lower())
    for ptype, pattern in PRODUCT_TYPE_HINTS:
        if pattern.search(n):
            return ptype
    return PRODUCT_TYPE_FALLBACK


# ---- The one taxonomy-dependent function ---------------------------------- #
# Identifying a make and model from a filename, driven by
# the repo's records: the make/model pairs of its product records (data/products/,
# lenses left out) and the makes with their aliases (data/makes/).
#
# Matching strategy, tuned for PRECISION over recall (a wrong identification costs Ben a
# correction; a blank he just fills in):
#   * Detect the manufacturer by a start-boundary match (a trailing digit is
#     allowed so glued model numbers like "Zorki4"/"Kiev88" still resolve).
#   * If a make is found, look for its models only — this stops a Leica file
#     matching a Hasselblad model, etc.
#   * Models are matched on word boundaries so years/hashes ("...2002",
#     "1953-2018") and substrings inside words ("removal") can't false-match a
#     short model like "200" or "EM".
#   * If no make is detected, fall back to a global search over *specific*
#     models only (>= 4 alnum chars, or an alphanumeric model like "K1000"),
#     and infer the make from the winning model.

def _spaced(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def _model_regex(model: str):
    """Compile a boundary-anchored regex for a model, tolerant of the separators
    used between the model's own tokens. Returns (regex, alnum_length)."""
    toks = [t for t in re.split(r"[^a-z0-9]+", model.lower()) if t]
    if not toks:
        return None, 0
    pat = r"(?<![a-z0-9])" + r"[\s_-]*".join(re.escape(t) for t in toks) + r"(?![a-z0-9])"
    return re.compile(pat), sum(len(t) for t in toks)


class Taxonomy:
    """Loaded once, reused for every filename."""

    def __init__(self, pairs: list, makes=None):
        """Models from `pairs`, [[make name, model]…] (site_records.make_model_pairs);
        makes and their aliases from the make records (vocabularies.MAKES), or
        `makes` in its shape."""
        self.ok = False
        self.man_terms = {}       # lowercase term -> canonical make
        self.models_by_make = {}  # make -> [(display, regex, alnum_len)]
        self.all_models = []      # (make, display, regex, alnum_len, has_digit)
        makes = vocabularies.MAKES if makes is None else makes
        for make in makes:
            self.man_terms[make["name"].lower()] = make["name"]
        for make in makes:
            for alias in make.get("aliases", []):
                self.man_terms[alias.lower()] = make["name"]
        for make, model in pairs:
            for variant in re.split(r"\s*/\s*", model):
                variant = variant.strip()
                if not variant:
                    continue
                rx, ln = _model_regex(variant)
                if not rx:
                    continue
                self.models_by_make.setdefault(make, []).append((model, rx, ln))
                has_digit = bool(re.search(r"\d", variant))
                self.all_models.append((make, model, rx, ln, has_digit, variant))
        self.ok = bool(pairs)

    def find_make(self, fs: str) -> str:
        for term, canon in sorted(self.man_terms.items(), key=lambda x: -len(x[0])):
            if re.search(r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z])", fs):
                return canon
        return ""

    def best_model_in_make(self, fs: str, make: str) -> str:
        best = None
        for disp, rx, ln in self.models_by_make.get(make, []):
            if ln < 2:
                continue
            if rx.search(fs) and (best is None or ln > best[0]):
                best = (ln, disp)
        return best[1] if best else ""

    def global_model(self, fs: str):
        best = None
        for make, disp, rx, ln, has_digit, variant in self.all_models:
            specific = ln >= 4 or (has_digit and re.search(r"[a-z]", variant))
            if not specific:
                continue
            if rx.search(fs) and (best is None or ln > best[0]):
                best = (ln, make, disp)
        return (best[1], best[2]) if best else ("", "")


_TAXONOMY = None


def _taxonomy() -> "Taxonomy":
    """The identifying tables, read from the records once per run (a product created
    during the run is identified from the next run on)."""
    global _TAXONOMY
    if _TAXONOMY is None:
        from pipeline import site_records
        _TAXONOMY = Taxonomy(site_records.make_model_pairs(vocabularies.REPO_ROOT))
    return _TAXONOMY


def identify_make_model(name: str, path: str):
    """Return (manufacturer, model) identified from the filename by the records."""
    tax = _taxonomy()
    if not tax.ok:
        return "", ""
    fs = _spaced(os.path.splitext(name)[0])
    make = tax.find_make(fs)
    model = tax.best_model_in_make(fs, make) if make else ""
    if not model:
        gmake, gmodel = tax.global_model(fs)
        if gmodel:
            if not make:
                make = gmake
            if make == gmake:
                model = gmodel
    return make, model


# --------------------------------------------------------------------------- #
# Enrichment (run 2)
# --------------------------------------------------------------------------- #

def sanitize_component(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "-", deaccent(s)).strip("-")


SITE_KEYWORD = "repaircameras.org"


def row_product(row: dict) -> tuple:
    """(make, model, product type) of what the row is about: its headline
    product's (site_records.product_of). Blank for an issue, a lesson or a row
    whose product isn't identified yet."""
    from pipeline import site_records
    return site_records.product_of(row)


def _make_model_pair(make: str, model: str):
    """[make, "make model"] — the model is never emitted on its own, because a
    bare "F2" or "AE-1" is useless as a search term without the make attached."""
    make, model = (make or "").strip(), (model or "").strip()
    out = [make] if make else []
    both = " ".join(x for x in (make, model) if x)
    if both and both != make:
        out.append(both)
    return out


def build_keywords(row: dict) -> str:
    make, model, ptype = row_product(row)
    parts = _make_model_pair(make, model)
    lesson = course_lessons.is_lesson(row)
    if lesson:
        parts.extend(course_lessons.keywords(row))
    # DocType and Series as separate words ("article, spt-journal"), as they are
    # separate fields on the Internet Archive.
    parts.extend(v for v in split_doc_key(doc_key(row)) if v)
    if ptype:
        parts.append(ptype)
    # and each other product it covers
    for mk, md in _covered(row):
        parts.extend(_make_model_pair(mk, md))
    if row_category(row) == "manuals":
        parts.append("manual")
    parts.append(SITE_KEYWORD)
    # de-dup, preserve order
    seen, out = set(), []
    for p in parts:
        if p.lower() not in seen:
            seen.add(p.lower())
            out.append(p)
    return ", ".join(out)


def row_category(row: dict) -> str:
    """The coarse category, always derived from DocType. There is no Category
    column: a stored copy could disagree with the doctype it comes from, and
    did — 34 rows sat at "articles" while their doctype said "publications"."""
    return doctype_to_category(doc_key(row))


def row_publication(row: dict) -> str:
    """The publication slug for a row, derived from its DocType. There is no
    Publication column: the doctype already says which journal it is, so storing
    it separately was a second copy that could disagree."""
    return PUBLICATION_TITLE.get(doc_key(row), "")


# Document keys whose author is fixed by their series, whatever camera they're
# about: National Camera wrote its guides, articles and repair course (lessons);
# the camera's maker didn't.
DOCTYPE_AUTHORS = {key: _SERIES[series]["author"]
                   for key, (_dt, series) in SERIES_DOCS.items() if _SERIES[series].get("author")}


def build_author(row: dict) -> str:
    """AuthorOverride when set. Otherwise: National Camera's documents are its own;
    manuals are authored by the manufacturer (unless Source says third-party);
    publications by the journal.
    Articles and guides are left blank — they're written by named individuals,
    which only the document says, so that's AuthorOverride's job."""
    if override(row, "Author"):
        return override(row, "Author")
    if doc_key(row) in DOCTYPE_AUTHORS:
        return DOCTYPE_AUTHORS[doc_key(row)]
    cat = row_category(row)
    if cat == "publications":
        # The series, not the folder: Service Notes shares the SPT Journal
        # folder but wasn't published by the SPT Journal.
        return publication_series(row)[0]
    if cat == "manuals":
        # A manual is its maker's, unless it's been found to be someone else's
        if (row.get("Source") or "").strip() == "third-party":
            return ""
        return row_product(row)[0]
    return ""


def _covered(row: dict) -> list:
    """(make, model) of each product the row covers besides its headline."""
    from pipeline import site_records
    return site_records.covered_names(row)


def join_and(items) -> str:
    """['FR I', 'FR II'] -> 'FR I and FR II'; three or more get commas."""
    items = [i for i in items if i]
    if len(items) <= 1:
        return items[0] if items else ""
    return f"{', '.join(items[:-1])} and {items[-1]}"


def publication_subject(row: dict) -> str:
    """What a journal article is *about* — "Nikon FG", its headline product.
    Blank for a whole issue, which is what tells the title and description
    builders which of the two they are looking at."""
    make, model, _type = row_product(row)
    return " ".join(x for x in (make, model) if x).strip()


def is_publication_article(row: dict) -> bool:
    return doc_key(row) in PUBLICATION_ARTICLE_SUFFIX


def is_publication_issue(row: dict) -> bool:
    """A whole number of the periodical, as opposed to an article inside one."""
    return doc_key(row) in PUBLICATION_ISSUE_TYPES


def issue_covered(row: dict):
    """Every camera an issue carries an article on, as ["Nikon Nikkormat EL", …].

    An issue has no headline, so every product in its Products is one it covers.
    """
    cams = [" ".join(x for x in (mk, md) if x).strip() for mk, md in _covered(row)]
    cams = [c for c in cams if c]
    if cams:
        return cams
    one = publication_subject(row)
    return [one] if one else []


def publication_fields(row: dict) -> dict:
    """Where an issue of a journal sits in its run: the series, the month and the
    label (IssueMonth and IssueLabel are stored from these).

    The site models a publication as a run of issues — data/series/<id>.md
    holds the run's title and description, and the issues join to it on
    this `publication` id (lib/publications.ts). So the id has to be the *series*
    slug, not the folder: SPT Service Notes shares the SPT Journal's folder but
    is a separate run with its own title and cover, the same distinction
    build_author already makes.

    Blank values are dropped rather than written as empty strings, because the
    site reads absence and emptiness differently: a missing `issue` falls back to
    the full title, which is what an annual index with no months wants, while an
    empty one would render a blank label. Only issues get these fields at all —
    an article is a document about a camera that happened to appear in a journal,
    not a number of it, so it has no place in the run.
    """
    if not is_publication_issue(row):
        return {}
    issue_date = row.get("IssueDate", "")
    fields = {
        "publication": publication_series(row)[1],
        # "1972-05". The site groups by date.slice(0, 4) and sorts on the whole
        # string, so the bare year an annual index produces still works.
        "date": issue_date_iso(issue_date),
        "issue": issue_months(issue_date),
    }
    return {k: v for k, v in fields.items() if v}


def publication_article_subject(row: dict) -> str:
    """The camera a row should be *titled* for — blank unless it really is a
    standalone article about one.

    A whole issue is titled for its date: the products it covers are a note
    about what's in it, which build_description names.
    """
    return "" if not is_publication_article(row) else publication_subject(row)


# Each derived column a person can override outright, and the column that does it.
# The builder returns the override when it isn't blank; the app copies it straight
# into a frozen row, where nothing re-derives.
OVERRIDES = {"Title": "TitleOverride", "Author": "AuthorOverride",
             "Description": "DescriptionOverride"}


def override(row: dict, col: str) -> str:
    return (row.get(OVERRIDES[col]) or "").strip()


def build_description(row: dict) -> str:
    if override(row, "Description"):
        return override(row, "Description")
    # No Source prefix: this used to open with the raw column value ("official
    # Parts List for the Pentax KM"), which reads badly as a sentence and just
    # repeats what the Source column already says.
    if course_lessons.is_lesson(row):
        # Same source of cameras as an issue: the list when there is one, else
        # the one make/model a supplement names.
        return course_lessons.build_description(row, join_and(issue_covered(row)))
    dt_disp = doctype_display(doc_key(row))
    make, model, _type = row_product(row)
    subject = " ".join(x for x in ("" if model_names_make(make, model) else make, model)
                       if x).strip()
    if row_category(row) == "publications":
        issue = (row.get("IssueDate") or "").strip()
        # An article about a camera says so; a whole issue reads as an issue of
        # its series, plus whatever camera it's on record as covering.
        article_subject = publication_article_subject(row)
        if article_subject:
            base = (PUBLICATION_PROSE.get(doc_key(row)) or publication_series(row)[0]
                    or "Publication")
            return f"{base} article on the {article_subject}"
        name, _slug, prose = publication_series(row)
        when = issue_phrase(issue)
        out = f"The {when} issue of {prose}" if when else (name or "Publication")
        # An issue is worth finding for what's inside it, so list the lot.
        covered = issue_covered(row)
        if not covered:
            return out
        word = "an article" if len(covered) == 1 else "articles"
        return f"{out}, with {word} on the {join_and(covered)}"
    label = author_title(row)
    if label:
        dt_disp = f"{author_named(row)} {label}".strip()
    if subject:
        return f"{dt_disp} for the {subject}".strip()
    return dt_disp.strip()


def build_title(row: dict) -> str:
    """Human title, written into the PDF's Title field by `process`.
    "Nikon F4 Parts List"; a journal article gets "Nikon FG SPT Article", a whole
    issue "SPT Journal 1975, September-October" — year before months so a list of
    titles sorts chronologically as plain text. TitleOverride wins outright."""
    if override(row, "Title"):
        return override(row, "Title")
    if course_lessons.is_lesson(row):
        return course_lessons.build_title(row)
    if row_category(row) == "publications":
        # An article is titled for the camera it covers — naming only the
        # journal would drop the one thing that distinguishes it from the other
        # 55 SPT rows.
        subject = publication_article_subject(row)
        suffix = PUBLICATION_ARTICLE_SUFFIX.get(doc_key(row))
        if subject and suffix:
            return f"{subject} {suffix}"
        name, _slug, _prose = publication_series(row)
        base = " ".join(x for x in (name, issue_display(row.get("IssueDate"))) if x).strip()
        if base:
            return base
    make, model, _type = row_product(row)
    if model_names_make(make, model):
        make = ""
    label = author_title(row)
    if label:
        return " ".join(b for b in (author_named(row), make, model, label) if b)
    bits = [make, model, doctype_display(doc_key(row)) if row.get("DocType") else ""]
    return " ".join(b for b in bits if b).strip()


def model_names_make(make: str, model: str) -> bool:
    """Whether a model starts with its make's name or an alias of it, as Fuji's
    "Fujica ST801" does (the brand the camera wore), so a title leaves the make
    out rather than reading "Fuji Fujica ST801"."""
    if not make or not model:
        return False
    names = {make.lower()}
    for record in vocabularies.MAKES:
        if record["name"].lower() == make.lower():
            names.update(a.lower() for a in record.get("aliases", []))
    first = model.split()[0].lower()
    return first in names and len(model.split()) > 1


def author_title(row: dict) -> str:
    """The label a row's author titles it with ("Service Note" for Rick Oleson's
    service notes), or "" when its author has no style of their own for its
    DocType (see AUTHOR_TITLES)."""
    how = AUTHOR_TITLES.get((doc_key(row), override(row, "Author")))
    return how["label"] if how else ""


def author_named(row: dict) -> str:
    """The author, when their style of title leads with them ("ProSeal …"), else
    "" ("Argus C3 Service Note" for Rick Oleson's)."""
    how = AUTHOR_TITLES.get((doc_key(row), override(row, "Author")))
    return override(row, "Author") if how and how["named"] else ""


def doctype_display(slug: str) -> str:
    """Display name for a DocType or a document key."""
    return DOC_DISPLAY.get(slug) or slug or "Document"


def normalise_filename(name: str) -> str:
    """Force a filename to lowercase kebab-case, keeping the extension.

    Applied to every output filename, whether generated or typed into
    NewFilename. sanitize_component() preserves case, so auto_filename would
    otherwise inherit the make and model's capitalisation and emit
    `Fuji-Fujica-ST605-service-manual.pdf`. The name reaches the Internet
    Archive as the file's name inside the item, where it can't be renamed, so
    it has to be right before the upload rather than tidied afterwards.
    """
    stem, ext = os.path.splitext((name or "").strip())
    return (norm(stem) or "document") + (ext.lower() or ".pdf")


# Where a Library document (about no product) is filed in processed-files/.
LIBRARY_DIR = "library"


def build_output_path(row: dict) -> str:
    """Destination relative to PROCESSED: <type>/<manufacturer>/<file>.

    Category (manuals/articles) is deliberately NOT a path level — the
    distinction doesn't matter for finding a file, and it made the tree depend on
    a value that's often unset, stranding documents under `_unclassified/`.

    Publications keep their own branch: they're grouped by journal rather than
    by camera make, which is the same <type>/<publisher>/<file> shape. Course
    lessons go under courses/, and Library documents (about no product) under
    library/.
    """
    fname = normalise_filename((row.get("NewFilename") or "").strip()
                               or auto_filename(row))
    cat = row_category(row)
    if cat == "publications":
        pub = sanitize_component(row_publication(row) or "misc")
        return os.path.join("publications", pub, fname)
    if course_lessons.is_lesson(row):
        return os.path.join(*course_lessons.OUTPUT_DIR, fname)
    from pipeline import site_records
    if site_records.is_library(row):
        return os.path.join(LIBRARY_DIR, fname)
    make, _model, ptype = row_product(row)
    return os.path.join(sanitize_component(ptype or "film-cameras"),
                        sanitize_component(make or "_unknown"), fname)


def strip_output_root(rel: str) -> str:
    """Drop a leading output-root segment, so sheets written before the root was
    dropped from OutputPath still resolve."""
    rel = (rel or "").strip().replace("\\", "/")
    head = rel.split("/", 1)
    if len(head) > 1 and head[0] in LEGACY_OUTPUT_ROOTS:
        return head[1]
    return rel


def resolve_output_path(row: dict) -> str:
    """Absolute destination under PROCESSED for a row's OutputPath."""
    rel = strip_output_root(row.get("OutputPath"))
    return os.path.join(PROCESSED, rel) if rel else ""


def auto_filename(row: dict) -> str:
    """The generated filename: the row's title (TitleOverride included), so the
    file says what the document is called — "Nikon F3 Repair Manual" ->
    nikon-f3-repair-manual.pdf. Journal issues and course lessons keep names
    built to sort instead. NewFilename, when set, wins (build_output_path)."""
    if course_lessons.is_lesson(row):
        return course_lessons.filename_stem(row) + ".pdf"
    if is_publication_issue(row):
        # An issue leads with a sortable numeric date, so a directory listing of
        # a run of the periodical is in publication order; the series name
        # follows, which is what keeps two series sharing this folder apart;
        # then the issue is named in words. The date appears twice on purpose,
        # doing two different jobs — `1975-09` sorts but can't say the issue ran
        # to October, `september-october-1975` says so but can't sort:
        #
        #     1975-09-spt-journal-september-october-1975.pdf
        _name, series, _prose = publication_series(row)
        series = sanitize_component(series or row_publication(row) or "publication")
        issue = row.get("IssueDate")
        stem = "-".join(x for x in (issue_date_iso(issue) or issue_slug(issue),
                                    series, issue_name_slug(issue)) if x)
        return (stem or series) + ".pdf"
    # A row that still derives has its title built now; a frozen one (ready)
    # keeps the title it was saved with, which may have been written by hand.
    title = (build_title(row) if row.get("State") in DERIVED_STATES or not row.get("Title")
             else row["Title"])
    return (sanitize_component(title) or "document") + ".pdf"


# --------------------------------------------------------------------------- #
# Reactive derivation
# --------------------------------------------------------------------------- #

# Recomputed from the key columns on EVERY scan. Correct a row's Products by
# hand and these follow on the next run — so don't hand-edit them, edit the key
# column instead and let it propagate.
DERIVERS = [
    ("Title", build_title),
    ("Author", build_author),
    ("Description", build_description),
    ("Keywords", build_keywords),
    ("OutputPath", build_output_path),
    ("IssueMonth", lambda row: publication_fields(row).get("date", "")),
    ("IssueLabel", lambda row: publication_fields(row).get("issue", "")),
]


def derive_row(row: dict, cols=None, registry=None) -> list:
    """Recompute the derived columns from the key columns. Unconditional — the
    caller is responsible for only passing rows the script still owns (State
    "new", or a row explicitly ticked for `recompute`). `cols` restricts which
    derived columns are rebuilt; None means all of them. Returns the names of the
    columns that changed. `registry` is the records the products are read from
    (site_records.default_registry() when None)."""
    from pipeline import site_records
    if registry is not None:
        with site_records.using(registry):
            return derive_row(row, cols)
    changed = []
    for col, fn in DERIVERS:
        if cols is not None and col not in cols:
            continue
        cur = (row.get(col) or "").strip()
        new = (fn(row) or "").strip()
        if new != cur:
            row[col] = new
            changed.append(col)
    return changed


def recompute_ticked(row: dict) -> bool:
    """True if the Recompute cell is ticked. Blank/"no"/anything unrecognised is
    False: the column drives an overwrite of hand-written text, so an unreadable
    value must never be read as consent."""
    return (row.get("Recompute") or "").strip().lower() in RECOMPUTE_TRUE


# --------------------------------------------------------------------------- #
# Spreadsheet I/O
# --------------------------------------------------------------------------- #

def sha256_short(path: str, n: int = 12) -> str:
    """Fast, stable file id: size + first 256 KB. Effectively unique for dedup,
    and far quicker than full-file hashing over a network mount. Swap to a
    full-content hash here if you ever need cryptographic certainty."""
    h = hashlib.sha256()
    size = os.path.getsize(path)
    h.update(str(size).encode())
    with open(path, "rb") as fh:
        h.update(fh.read(256 * 1024))
    return h.hexdigest()[:n]


# --------------------------------------------------------------------------- #
# Perceptual fingerprint (optional, cached)
#
# FileID (byte hash) collapses *identical* copies. It cannot see that two
# differently-named files, or a re-scan, are the same document. A perceptual
# hash (dHash) plus the page count catches those: page count survives any
# recompression exactly, and the dHash survives recompression/rescaling.
#
# We hash the page HALFWAY through the document, not the first page. Many of
# these manuals/parts lists share a near-identical cover sheet (e.g. every Canon
# EF lens parts list opens with the same template), so a first-page hash falsely
# collapses genuinely different documents. A mid-document page is specific to the
# actual content and separates them cleanly.
#
# Requires poppler (pdftoppm/pdfinfo) and Pillow; if either is missing,
# fingerprinting is skipped gracefully and scan behaves as before.
# --------------------------------------------------------------------------- #

FINGERPRINT_CACHE = os.path.join(MANUALS_ROOT, "fingerprint-cache.json")
RENDER_DPI = 30          # low DPI: enough for a robust page hash, fast
DEDUP_DIST = 8           # <= this Hamming distance (same page count) = same doc
FP_VERSION = 2           # bump when the hash definition changes -> old cache entries recomputed


def _hamming(a: int, b: int) -> int:
    return bin(a ^ b).count("1")


def _mid_page(pages: int) -> int:
    """1-based index of the page ~halfway through a `pages`-long document."""
    if not pages or pages < 1:
        return 1
    return min(pages, pages // 2 + 1)


def _dhash_from_png(png_path: str, hs: int = 8) -> int:
    from PIL import Image
    img = Image.open(png_path).convert("L").resize((hs + 1, hs), Image.LANCZOS)
    px = img.tobytes()                        # L mode: one byte per pixel
    bits = 0
    for r in range(hs):
        row = px[r * (hs + 1):(r + 1) * (hs + 1)]
        for c in range(hs):
            bits = (bits << 1) | (1 if row[c] < row[c + 1] else 0)
    return bits


def _page_dhash(pdf_path: str, page: int):
    """dHash of a single 1-based page rendered at RENDER_DPI."""
    import subprocess
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        out = os.path.join(td, "p")
        try:
            subprocess.run(
                ["pdftoppm", "-png", "-f", str(page), "-l", str(page),
                 "-r", str(RENDER_DPI), "-singlefile", pdf_path, out],
                check=True, capture_output=True, timeout=120,
            )
        except Exception:
            return None
        png = out + ".png"
        if not os.path.exists(png):
            return None
        try:
            return _dhash_from_png(png)
        except Exception:
            return None


def _pdf_page_count(pdf_path: str):
    import subprocess
    try:
        out = subprocess.run(["pdfinfo", pdf_path], capture_output=True,
                             text=True, timeout=60).stdout
        for line in out.splitlines():
            if line.startswith("Pages:"):
                return int(line.split(":")[1].strip())
    except Exception:
        pass
    return None


_FP_CACHE = None


def _load_fp_cache() -> dict:
    global _FP_CACHE
    if _FP_CACHE is None:
        if os.path.exists(FINGERPRINT_CACHE):
            try:
                _FP_CACHE = json.load(open(FINGERPRINT_CACHE))
            except Exception:
                _FP_CACHE = {}
        else:
            _FP_CACHE = {}
    return _FP_CACHE


def _save_fp_cache():
    if _FP_CACHE is None:
        return
    tmp = FINGERPRINT_CACHE + ".tmp"
    json.dump(_FP_CACHE, open(tmp, "w"))
    os.replace(tmp, FINGERPRINT_CACHE)


def fingerprint_available() -> bool:
    """True if poppler + Pillow are usable in this environment."""
    import shutil
    if not shutil.which("pdftoppm") or not shutil.which("pdfinfo"):
        return False
    try:
        import PIL  # noqa: F401
    except Exception:
        return False
    return True


def fingerprint_file(path: str):
    """Return (pages, dhash) for a PDF, cached by path+size+mtime. Either value
    may be None if the tools/render fail."""
    cache = _load_fp_cache()
    try:
        st = os.stat(path)
    except FileNotFoundError:
        return None, None
    ent = cache.get(path)
    if (ent and ent.get("v") == FP_VERSION
            and ent.get("size") == st.st_size and ent.get("mtime") == int(st.st_mtime)):
        return ent.get("pages"), ent.get("dhash")
    pages = _pdf_page_count(path)
    dh = _page_dhash(path, _mid_page(pages)) if pages else None
    cache[path] = {"v": FP_VERSION, "size": st.st_size, "mtime": int(st.st_mtime),
                   "pages": pages, "dhash": dh}
    return pages, dh


def library_store() -> LibraryStore:
    """The store for LIBRARY_PATH. One per path, so the baseline remembered by
    load_library() is the one save_library() merges against."""
    global _STORE
    if _STORE is None or _STORE.path != LIBRARY_PATH:
        _STORE = LibraryStore(LIBRARY_PATH, COLUMNS)
    return _STORE


_STORE = None


def load_library() -> list:
    rows = library_store().load()
    for row in rows:
        normalise_legacy_values(row)
    return rows


def normalise_legacy_values(row: dict):
    """Values older versions wrote, fixed on read. Done here rather than in
    derivation because "ready"/"processed" rows are frozen and would otherwise
    keep the stale form forever."""
    # "enriched" was set by the old separate enrich run, "scanned" was a
    # short-lived name for "new" itself.
    if row.get("State") in ("enriched", "scanned"):
        row["State"] = "new"
    # OutputPath used to carry the output root.
    if row.get("OutputPath"):
        row["OutputPath"] = strip_output_root(row["OutputPath"])
    # IssueDate used to be human text ("September-October 1975"), which sorts by
    # month name.
    if row.get("IssueDate"):
        row["IssueDate"] = issue_slug(row["IssueDate"]) or row["IssueDate"]


def save_library(rows):
    """Write rows back, merging with anything another process saved meanwhile
    (see library_store.py). Same-field conflicts are reported, ours winning."""
    result = library_store().save(rows)
    for c in result.conflicts:
        print(f"      warning: {c.row_id} {c.column} was also changed elsewhere "
              f"({c.disk_value!r}); kept {c.our_value!r}")


def backup_library(what: str) -> str:
    """Timestamped copy into BACKUP_DIR, named for the change about to happen."""
    return library_store().backup(BACKUP_DIR, what)


def iter_incoming_pdfs():
    """Every PDF anywhere under raw-files/. There used to be an allow-list of
    subfolders here; it was a standing trap, because a new folder was ingested
    only if you remembered to add it and otherwise sat there while scan reported
    "0 added" without saying why. Anything you don't want in the sheet should not
    be under raw-files/ — this is also what prune measures against, so a row whose
    file isn't here at all is dropped."""
    if not os.path.isdir(INCOMING):
        return
    for dp, _dn, fns in os.walk(INCOMING):
        for f in fns:
            if f.lower().endswith(".pdf"):
                yield os.path.join(dp, f)


# --------------------------------------------------------------------------- #
# Console progress
#
# The long passes (hashing + rendering a page per PDF, then rewriting the sheet)
# are silent for minutes on a 1000-file tree, which is indistinguishable from a
# hang. One rewriting line is enough — but only on a terminal: redirected to a
# file or a pipe, \r just produces one enormous unreadable line, so there we
# fall back to a plain line every `every` items.
# --------------------------------------------------------------------------- #

class Progress:
    """A single self-rewriting progress line. Call tick() per item, done() at the end."""

    def __init__(self, total: int, label: str, every: int = 50, stream=None):
        self.total, self.label, self.every = total, label, every
        self.stream = stream or sys.stdout
        self.tty = hasattr(self.stream, "isatty") and self.stream.isatty()
        self.n = 0
        self.painted = 0          # width of the last line drawn, so we can erase it

    def _text(self, detail: str) -> str:
        w = len(str(self.total))
        pct = f"{100 * self.n // self.total:3d}%" if self.total else "   ?"
        s = f"      {self.label} {self.n:{w}d}/{self.total} {pct}"
        return f"{s}  {detail}" if detail else s

    def tick(self, detail: str = "", n: int = 1):
        self.n += n
        if self.tty:
            import shutil
            # Truncate: a line that wraps can no longer be erased by one \r.
            s = self._text(detail)[:shutil.get_terminal_size().columns - 1]
            self.stream.write("\r" + s + " " * max(0, self.painted - len(s)))
            self.stream.flush()
            self.painted = len(s)
        elif self.n % self.every == 0 or self.n == self.total:
            self.stream.write(self._text(detail) + "\n")
            self.stream.flush()

    def done(self):
        """Erase the line — the caller's summary is the record worth keeping."""
        if self.tty and self.painted:
            self.stream.write("\r" + " " * self.painted + "\r")
            self.stream.flush()
            self.painted = 0


def _short(name: str, width: int = 44) -> str:
    """Filename trimmed from the LEFT: the tail is what distinguishes these files."""
    return name if len(name) <= width else "…" + name[-(width - 1):]


# --------------------------------------------------------------------------- #
# Commands
# --------------------------------------------------------------------------- #

def cmd_scan(args, status=None):
    """`status` is the caller's pipeline.progress.Progress when process runs the
    scan; run on its own, scan makes one from --status-lines and ends with
    "Finished", as process does."""
    from pipeline.progress import Progress as StatusLines
    own_status = status is None
    if own_status:
        status = StatusLines(enabled=getattr(args, "status_lines", False))
    if getattr(args, "backup", False) and not args.dry_run and os.path.exists(LIBRARY_PATH):
        print(f"scan: library backed up to {backup_library('scan')}")
    print(f"scan: reading {os.path.basename(LIBRARY_PATH)} …")
    rows = load_library()
    by_id = {r["FileID"]: r for r in rows if r.get("FileID")}
    added = refreshed = dup = 0
    seen_ids = set()          # FileIDs actually present in incoming/ this run
    paths_by_id = {}          # FileID -> set of rel paths seen this run

    do_fp = not args.no_fingerprint and fingerprint_available()
    if not args.no_fingerprint and not do_fp:
        print("      note: fingerprinting skipped (needs poppler + Pillow); "
              "run `pip install pillow` and install poppler to enable content-dedup.")
    fp_done = fp_new = 0

    def _maybe_fingerprint(row, path):
        nonlocal fp_done, fp_new
        if not do_fp:
            return
        cache = _load_fp_cache()
        ent = cache.get(path)
        fresh = bool(ent and ent.get("v") == FP_VERSION)  # already at current hash version
        pages, dh = fingerprint_file(path)                 # recomputes if new/stale
        row["Pages"] = "" if pages is None else str(pages)
        row["Fingerprint"] = "" if dh is None else str(dh)
        fp_done += 1
        if not fresh:
            fp_new += 1
        if fp_done % 25 == 0:
            _save_fp_cache()

    # Materialised rather than streamed so the progress line has a denominator;
    # it's a list of paths, not of file contents.
    incoming = list(iter_incoming_pdfs())
    print(f"      {len(rows)} row(s) in the library, {len(incoming)} PDF(s) under "
          f"{os.path.basename(INCOMING)}/")
    prog = Progress(len(incoming), "scanning")
    status.stage("scan", "Scanning raw-files/", len(incoming))

    for n, path in enumerate(incoming, 1):
        prog.tick(_short(os.path.basename(path)))
        status.item(n, os.path.basename(path))
        fid = sha256_short(path)
        rel = os.path.relpath(path, INCOMING)
        name = os.path.basename(path)
        seen_ids.add(fid)
        paths_by_id.setdefault(fid, set()).add(rel)

        if fid in by_id:
            row = by_id[fid]
            # duplicate copy of an already-registered file
            if rel not in (row.get("RawPath", ""), *row.get("Notes", "").split(" | ")):
                note = row.get("Notes", "")
                if rel not in note:
                    row["Notes"] = (note + " | " if note else "") + "dup: " + rel
                    dup += 1
            # Only still-"new" rows are ours to touch. Identifying fills BLANK key
            # cells only (unless --force-refresh): anything you typed stands, and
            # becomes the input the derived columns are computed from.
            if row.get("State") == "new":
                refreshed += apply_identification(row, name, path,
                                           force=args.force_refresh)
            _maybe_fingerprint(row, path)  # refreshes new + version-stale entries
            continue

        row = {c: "" for c in COLUMNS}
        row.update(FileID=fid, RawPath=rel, State="new")
        apply_identification(row, name, path, force=True)
        _maybe_fingerprint(row, path)
        rows.append(row)
        by_id[fid] = row
        added += 1

    prog.done()

    # --- reconcile the sheet with what's actually in incoming/ --------------- #
    # If a file's primary RawPath is gone but a duplicate copy survives, repoint.
    repointed = 0
    for row in rows:
        fid = row.get("FileID")
        if fid in seen_ids and row.get("RawPath") not in paths_by_id.get(fid, set()):
            row["RawPath"] = sorted(paths_by_id[fid])[0]
            repointed += 1

    # Drop rows whose file has been removed from incoming/. A row already on the
    # Internet Archive is the ledger of that item, so it is kept and only flagged.
    kept, pruned, orphaned_processed = [], [], []
    for row in rows:
        fid = row.get("FileID")
        if fid in seen_ids:
            kept.append(row)
        elif row.get("State") in HAS_ARCHIVE_ITEM_STATES:
            note = row.get("Notes", "")
            if "raw removed from incoming" not in note:
                row["Notes"] = (note + " | " if note else "") + "raw removed from incoming"
            orphaned_processed.append(row)
            kept.append(row)
        else:
            pruned.append(row)

    if args.no_prune and pruned:
        kept.extend(pruned)  # keep them; just report below

    # --- content-level dedup (perceptual) ----------------------------------- #
    # Byte-identical copies already collapsed into one FileID above. This second
    # pass catches the same *document* under a different name / a re-scan: same
    # exact page count AND a near-identical first page. Non-destructive — the
    # later copy is just flagged in Notes so you can decide what to keep.
    content_dups = 0
    status.stage("scan", "Checking for duplicates")
    if do_fp:
        print("      comparing fingerprints …")
        _save_fp_cache()
        # These flags are script-managed: recompute them from scratch every scan
        # so a changed hash definition (or a moved/removed file) never leaves a
        # stale flag behind. Strip any prior "content-dup of ..." segments first,
        # preserving every other Notes segment (dup:, raw removed, user notes).
        for row in kept:
            note = row.get("Notes", "")
            if "content-dup of" in note:
                segs = [s for s in note.split(" | ")
                        if not s.strip().startswith("content-dup of")]
                row["Notes"] = " | ".join(segs)
        groups = {}
        for row in kept:
            dh, pg = row.get("Fingerprint"), row.get("Pages")
            if dh and pg:
                groups.setdefault(pg, []).append(row)
        for grp in groups.values():
            for i, a in enumerate(grp):
                for b in grp[i + 1:]:
                    if _hamming(int(a["Fingerprint"]), int(b["Fingerprint"])) <= DEDUP_DIST:
                        note_b = b.get("Notes", "")
                        tag = "content-dup of " + a.get("FileID", "")
                        b["Notes"] = (note_b + " | " if note_b else "") + tag
                        content_dups += 1

    # --- derive ------------------------------------------------------------- #
    # Pure functions of the key columns, so recompute on every run — but only for
    # rows still in "new" or "guessed". Moving a row to "ready" is how you take ownership
    # of it: from then on scan leaves every column alone, so a hand-written
    # Description or Keyword set survives. "processed" rows are the published
    # ledger and are frozen for the same reason.
    derived_rows, derived_cols = 0, {}
    for row in kept:
        if row.get("State") not in DERIVED_STATES:
            continue
        changed = derive_row(row)
        if changed:
            derived_rows += 1
            for c in changed:
                derived_cols[c] = derived_cols.get(c, 0) + 1

    # --- suspected duplicates (make + model + page count) -------------------- #
    # After derivation, and over every kept row, because a twin can be any row —
    # a processed one most usefully. Only new/guessed rows are written to.
    import duplicates
    duplicates.refresh(kept)
    # Pairs find_duplicates.py proved to be the same scan, set aside without asking
    # (duplicates.settle has the rules); everything less certain stays a suggestion.
    settled = (duplicates.settle(kept, prefer=args.prefer or ())
               if args.settle_duplicates else [])
    suspected = sum(1 for r in kept if r.get("State") in DERIVED_STATES
                    and r.get("DuplicateOf"))

    if args.dry_run:
        print("      dry run: nothing written")
    else:
        print(f"      writing {len(kept)} row(s) to {os.path.basename(LIBRARY_PATH)} …")
        save_library(kept)
    print(f"scan: {added} added, {refreshed} refreshed, {dup} duplicate paths noted, "
          f"{repointed} repointed.")
    if derived_rows:
        detail = ", ".join(f"{c} {n}" for c, n in sorted(derived_cols.items()))
        print(f"      derived {derived_rows} row(s): {detail}")
    if args.settle_duplicates:
        verb = "would set" if args.dry_run else "set"
        print(f"      {verb} {len(settled)} certain duplicate(s) aside:")
        for drop, keep, reason in settled:
            print(f"        - {drop['RawPath']} [{drop['FileID']}]")
            print(f"            keeps {keep['RawPath']} [{keep['FileID']}, {keep['State']}]: "
                  f"{reason}")
    if suspected:
        print(f"      {suspected} new/guessed row(s) look like duplicates (DuplicateOf); "
              "compare them in the library app.")
    if do_fp:
        print(f"      fingerprinted {fp_done} file(s) ({fp_new} newly rendered); "
              f"{content_dups} content-duplicate row(s) flagged.")
    if pruned:
        verb = "would prune" if args.no_prune else "pruned"
        print(f"      {verb} {len(pruned)} row(s) whose file left incoming/:")
        for r in pruned:
            print(f"        - [{r.get('State')}] {r.get('RawPath')}")
    if orphaned_processed:
        print(f"      note: {len(orphaned_processed)} row(s) on the Internet Archive kept "
              f"though their raw is gone (published ledger):")
        # "Gone" means the FileID is gone, which is not the same as the path being
        # gone: a file re-downloaded in a different version keeps its name but
        # hashes differently, so the old row orphans while a fresh "new" row
        # appears at the very same RawPath. Say which of the two happened —
        # a replacement wants looking at, a genuine deletion usually doesn't.
        for r in orphaned_processed:
            raw = r.get("RawPath") or ""
            live = raw in {p for ps in paths_by_id.values() for p in ps}
            why = "replaced by a different file at the same path" if live else "deleted"
            print(f"        - {r.get('Title') or '(untitled)'}  [{why}]")
            print(f"          raw:     {raw}")
            print(f"          archive: {r.get('ArchiveId') or '(none)'}")
    if not args.dry_run:
        print(f"      library now has {len(kept)} rows -> {LIBRARY_PATH}")
    if own_status:
        status.stage("done", "Finished")


def cmd_recompute(args):
    """Rebuild the derived columns on rows ticked Recompute — any State but the
    ON_ARCHIVE_STATES (uploaded, processed, corrected).

    Derivation normally only reaches "new" rows, which is what stops scan
    regenerating a hand-written Description — but it also means a fix to
    build_title() can never reach a row you've already reviewed. Ticking
    Recompute is the per-row exception: it says "this one is yours again".

    A row on the Internet Archive is the exception to the exception, and is
    skipped however it's ticked: its values are the ones on IA (and, once
    processed, on the site), and this command updates neither, so re-deriving
    would only make the library disagree with both. No flag overrides it;
    correct the row in the app if you mean it — `process` then sends the
    change to IA.

    The tick is cleared once the row has been rebuilt, so it's a one-shot
    instruction rather than a permanent setting. That matters because it makes a
    ticked cell mean "still to do" — you can leave ticks in the sheet as a
    worklist and run this whenever.

    It re-identifies the key columns too, because a derived column is only as good
    as its inputs: improved filename rules are no use if IssueDate stays blank on the
    row that needed it. Blank cells only by default, exactly as scan does, so
    anything you typed survives. --force-refresh re-identifies even non-blank ones,
    which is how a corrected taxonomy reaches a frozen row — scoped to the rows
    you ticked, unlike `scan --force-refresh` which re-identifies every `new` row
    in the sheet."""
    rows = load_library()

    cols = None
    if args.cols:
        known = [c for c, _ in DERIVERS]
        cols = [c.strip() for c in args.cols.split(",") if c.strip()]
        unknown = [c for c in cols if c not in known]
        if unknown:
            print(f"recompute: not derived columns: {', '.join(unknown)}")
            print(f"           pick from: {', '.join(known)}")
            return 1

    todo = [r for r in rows if recompute_ticked(r)]
    if args.only:
        needle = args.only.lower()
        todo = [r for r in todo
                if needle in (r.get("RawPath", "") + r.get("Title", "")).lower()]

    # Rows on the Internet Archive are never touched here, tick or no tick: their
    # Title and Description are the ones on IA (and on the site once processed),
    # and nothing here updates either. There is deliberately no override flag —
    # correct the row in the app (Reopen, edit, Save) if you mean it.
    held = [r for r in todo if (r.get("State") or "").strip() in ON_ARCHIVE_STATES]
    todo = [r for r in todo if (r.get("State") or "").strip() not in ON_ARCHIVE_STATES]

    if not todo and not held:
        print("recompute: nothing ticked. Set Recompute to 'yes' on the rows you "
              "want rebuilt, then re-run.")
        return 0

    if held:
        # Named rather than counted: a ticked processed row is either a slip or
        # a deliberate wish, and both need the user to see which rows they are.
        print(f"recompute: SKIPPING {len(held)} row(s) already on the Internet Archive "
              "— never re-derived:")
        for row in held[:10]:
            print(f"             {row.get('RawPath') or row.get('FileID') or '(no path)'}")
        if len(held) > 10:
            print(f"             …and {len(held) - 10} more")
        print("           Their ticks are left in place. To change one, correct it in "
              "the app (Reopen, edit, Save); `process` sends it.\n")
    if not todo:
        print("recompute: nothing left to do.")
        return 0

    what = ", ".join(cols) if cols else "every derived column"
    # --cols names derived columns, so it's also a request not to touch anything
    # else; re-identifying key columns under it would change columns not asked for.
    reidentify = cols is None
    how = " (re-identifying key columns too)" if reidentify and args.force_refresh else ""
    print(f"recompute: {len(todo)} row(s) ticked; rebuilding {what}{how}.")
    if reidentify and args.force_refresh:
        # The filename rules are weaker than a person: it reads DocType out of the
        # filename, so a hand-set spt-article on SPT-Canon-FTb-service.pdf goes
        # back to service-manual. Scope with --only and read the diff.
        print("           WARNING — this overwrites key columns you set by hand, "
              "DocType included.\n"
              "           Check the diff below, or re-run with --dry-run first.")
    print()

    tracked = [c for c, _ in DERIVERS] + (IDENTIFIED_KEY_COLUMNS if reidentify else [])
    changed_rows = 0
    changed_cols = {}
    for row in todo:
        before = {c: (row.get(c) or "").strip() for c in tracked}
        changed = []
        if reidentify:
            name = os.path.basename(row.get("RawPath") or "")
            apply_identification(row, name, row.get("RawPath") or "", args.force_refresh)
            changed += [c for c in IDENTIFIED_KEY_COLUMNS
                        if (row.get(c) or "").strip() != before[c]]
        changed += derive_row(row, cols=cols)
        label = row.get("RawPath") or row.get("FileID") or "(no path)"
        if not changed:
            if args.verbose:
                print(f"  =     {label}\n        already up to date")
            continue
        changed_rows += 1
        print(f"  {'would edit' if args.dry_run else 'edit'}  {label}")
        for c in changed:
            changed_cols[c] = changed_cols.get(c, 0) + 1
            print(f"        {c}:")
            print(f"          was: {before[c]!r}")
            print(f"          now: {row.get(c)!r}")

    # One-shot: the tick is consumed by the run that acts on it, so a ticked cell
    # always reads as "still to do". Cleared on every row that was considered,
    # including ones that came out identical — they've had their turn. Rows the
    # --only filter excluded are not in `todo`, so they keep their tick; so do
    # the processed rows held back above, deliberately — the skip message is
    # then repeated every run instead of the tick vanishing silently.
    if not args.dry_run:
        for row in todo:
            row["Recompute"] = ""

    if args.dry_run:
        print(f"\nrecompute: would change {changed_rows} of {len(todo)} ticked row(s). "
              "DRY RUN — nothing written.")
        return 0

    dest = backup_library("pre-recompute")
    print(f"\n      backed up to {os.path.relpath(dest, MANUALS_ROOT)}")
    save_library(rows)
    detail = ", ".join(f"{c} {n}" for c, n in sorted(changed_cols.items())) or "nothing"
    print(f"recompute: changed {changed_rows} of {len(todo)} ticked row(s) ({detail}); "
          f"ticks cleared.")
    if changed_rows and any(r.get("ArchiveId") for r in todo):
        print("         Some of these are already on the Internet Archive — the next "
              "`process` sends the new metadata to those items.")
    return 0


def apply_identification(row: dict, name: str, path: str, force: bool) -> int:
    """Fill the key columns identified from the filename. If not force, only fill blanks. Returns 1 if changed."""
    slug, needs_date = identify_doc_key(name, path)
    doctype, series = split_doc_key(slug)
    make, model = identify_make_model(name, path)
    lesson_key = doctype == course_lessons.DOCTYPE
    # An issue or a lesson has no headline product
    has_product = slug not in PUBLICATION_ISSUE_TYPES and not lesson_key
    lesson, part = course_lessons.identify_lesson(name) if lesson_key else ("", "")
    from pipeline import site_records
    product = site_records.default_registry().resolve(make, model) if model else None
    identified = {
        # Only a model with a record is identified (identify_make_model reads the
        # records), so the headline is its id. A make alone identifies nothing.
        "Products": (product or "") if has_product else "",
        "DocType": doctype,
        "Series": series,
        "Source": identify_source(slug),
        "AuthorOverride": identify_author(name, path),
        # Publications only: a month+year in any other filename is unlikely to
        # be an issue number. It's what separates one journal issue from the
        # next in the title and the output path, so a blank one collides.
        # A bare year counts only on a whole issue, where it's an annual index.
        "IssueDate": (identify_issue_date(name, year_only_ok=slug in PUBLICATION_ISSUE_TYPES)
                      if slug in PUBLICATION_TITLE else ""),
        # LessonTitle isn't in the filename; identify reads it off the page.
        "Lesson": lesson,
        "LessonPart": part,
    }
    changed = False
    for k, v in identified.items():
        if not v:
            continue
        if force or not (row.get(k) or "").strip():
            if row.get(k) != v:
                row[k] = v
                changed = True
    return 1 if changed else 0


# Column -> PDF metadata field. Matches the repo's own bin/pdf-metadata.js, which
# is what the already-published files were tagged with: Title/Subject/Author, an
# empty Creator and the site as Producer. Keywords is ours — that tool doesn't set
# it, so most published files have none.
# A row must have these before `process` will touch it. Each one ends up baked
# into something awkward to change afterwards:
#   Title, Description  -> the PDF's own metadata and the IA item's title/description
#   Products            -> its headline gives the output path (<type>/<make>/) and
#                          the IA `manufacturer`, `model` and `producttype` fields
#   DocType             -> the IA `documenttype`, and drives Source and the category
# Author is not required: build_author leaves it blank for articles by design.
REQUIRED_FOR_PROCESS = ["Title", "Description", "Products", "DocType"]

# A whole issue of a journal needs only those first two. Not a relaxation of the
# rule above so much as the same rule applied to a different kind of document:
# an issue carries articles on a dozen bodies from as many makes, so it has no
# headline product (Products, when set, lists what it covers for the description),
# and build_output_path() sends publications to publications/<journal>/.
# DocType isn't listed because it can't be blank — it's what identified the row as
# an issue in the first place.
REQUIRED_FOR_PUBLICATION_ISSUE = ["Title", "Description"]


# A course lesson likewise: it's about a lesson, not a camera, so there is no
# headline product to be missing, and build_output_path() files it under courses/
# rather than <producttype>/<make>/.
REQUIRED_FOR_COURSE_LESSON = ["Title", "Description"]


# A Library document is about no product (site_records.is_library), so it has
# nothing to be named or described by: its printed title and a description are
# written by hand, and the title names its file (library/<title>.pdf).
REQUIRED_FOR_LIBRARY = ["TitleOverride", "DescriptionOverride", "Title", "Description",
                        "DocType"]


def required_for_process(row: dict) -> list:
    """The columns this particular row has to have filled before `process` runs."""
    if is_publication_issue(row):
        return REQUIRED_FOR_PUBLICATION_ISSUE
    if course_lessons.is_lesson(row):
        return REQUIRED_FOR_COURSE_LESSON
    from pipeline import site_records
    if site_records.is_library(row):
        return REQUIRED_FOR_LIBRARY
    return REQUIRED_FOR_PROCESS

PDF_METADATA = [
    ("dc:title", "Title"),
    ("dc:description", "Description"),
    ("dc:creator", "Author"),
    ("pdf:Keywords", "Keywords"),
]
PDF_PRODUCER = "https://repaircameras.org"


def tag_pdf(src: str, dst: str, row: dict):
    """Copy src -> dst, writing the sheet's metadata into it and linearizing.
    Also drops an unusable /AcroForm, which IA rejects (see pipeline/pdf_repair.py),
    so a file already staged with one is fixed by re-tagging, not recompressing."""
    import pikepdf

    from pipeline import pdf_repair

    os.makedirs(os.path.dirname(dst), exist_ok=True)
    # When re-tagging a file that's already staged, src IS dst — pikepdf can't
    # save over the file it has open, so write beside it and swap.
    in_place = os.path.exists(dst) and os.path.exists(src) and os.path.samefile(src, dst)
    out = dst + ".tagging" if in_place else dst
    with pikepdf.open(src) as pdf:
        if pdf_repair.drop_unusable_form(pdf):
            print("        dropped an empty/broken form (/AcroForm) IA would reject")
        if pdf_repair.repair_layers(pdf):
            print("        repaired layers (/OCProperties) IA would reject")
        if links := pdf_repair.drop_broken_links(pdf):
            print(f"        dropped {links} link(s) to pages that aren't there")
        if profiles := pdf_repair.drop_broken_profiles(pdf):
            print(f"        dropped {profiles} corrupted colour profile(s)")
        # set_pikepdf_as_editor=False: otherwise pikepdf stamps itself into
        # xmp:CreatorTool and overwrites what we set below.
        with pdf.open_metadata(set_pikepdf_as_editor=False) as meta:
            for field, col in PDF_METADATA:
                value = (row.get(col) or "").strip()
                # dc:creator is an Array in XMP, not a scalar
                meta[field] = [value] if field == "dc:creator" else value
            meta["xmp:CreatorTool"] = ""
            meta["pdf:Producer"] = PDF_PRODUCER
        # linearize = "fast web view": moves the xref up front so a reader can
        # show page 1 before the whole file has downloaded.
        pdf.save(out, linearize=True)
    if in_place:
        os.replace(out, dst)


# --------------------------------------------------------------------------- #
# Compression
# --------------------------------------------------------------------------- #

# A row with nothing staged at its OutputPath is a raw scan, and has to be
# compressed before it's worth uploading.
#
# The compressor is a separate project (~/Documents/personal/projects/pdfCompress).
# It is NOT a dependency of this one and is deliberately not imported: it lives in
# its own venv and shells out to ghostscript, jbig2enc, qpdf and poppler. So it's
# invoked as a subprocess, and located at run time rather than hard-wired.
PDFCOMPRESS_ENV = "PDFCOMPRESS"
PDFCOMPRESS_FALLBACKS = (
    os.path.expanduser("~/Documents/personal/projects/pdfCompress/venv/bin/pdfcompress"),
)

# Resolution targets. Set here rather than inherited from pdfcompress's own
# defaults (300/150), so the choice is recorded where the corpus it was chosen
# for is documented. Colour is always preserved — --grayscale is never passed by
# default, because these are camera manuals whose colour plates carry
# information.
#
# Measured on this corpus (70 files sampled of the 711 needing compression:
# ~49% bilevel images, ~32% colour, ~18% grayscale; DPI peaks at 300, with a
# long tail at 400-600):
#
#   Contone, 12pp RGB @300dpi     150 -> 63% smaller   (screen resolution)
#                                 200 -> 36% smaller   <- chosen
#                                 300 ->  1% smaller   (no downsample at all)
#   Bilevel, 13pp CCITT @600dpi   300 -> 73% smaller   <- chosen
#                                 600 -> 43% smaller   (2.1x the output)
#
# 200 for contone is the print/web compromise: it keeps more than the 150
# default for anything printed, while still halving the 400-600dpi tail. 300 for
# bilevel is already print quality for line art — 600 doubles the file to
# sharpen hatching that a laser printer won't resolve anyway.
COMPRESS_MONO_DPI = 300
COMPRESS_COLOR_DPI = 200
# The compressed copy is only used when it's under this share of the original's
# size: a smaller saving isn't worth re-encoding the scan for.
COMPRESS_WORTHWHILE_PERCENT = 80


def _is_exe(path: str) -> bool:
    return bool(path) and os.path.isfile(path) and os.access(path, os.X_OK)


def find_pdfcompress():
    """(path, message). Resolved once up front so a batch can't die halfway in,
    the same reason ia_credentials_ok() exists.

    $PDFCOMPRESS wins, then PATH, then the checkout's own venv — which is where
    it actually lives here, since `pip install .` was never run into a shared
    environment."""
    explicit = (os.environ.get(PDFCOMPRESS_ENV) or "").strip()
    if explicit:
        if _is_exe(explicit):
            return explicit, ""
        return None, f"${PDFCOMPRESS_ENV} is set to {explicit!r}, which isn't an executable"
    found = shutil.which("pdfcompress")
    if found:
        return found, ""
    for cand in PDFCOMPRESS_FALLBACKS:
        if _is_exe(cand):
            return cand, ""
    return None, ("`pdfcompress` isn't on PATH and isn't in the usual checkout. "
                  f"Point ${PDFCOMPRESS_ENV} at it, or `pip install -e "
                  "~/Documents/personal/projects/pdfCompress`.")


def compress_options(args) -> list:
    """The pdfcompress flags implied by our own, passed straight through."""
    opts = []
    if getattr(args, "grayscale", False):
        opts.append("--grayscale")
    if getattr(args, "mono_dpi", None):
        opts += ["--mono-dpi", str(args.mono_dpi)]
    if getattr(args, "color_dpi", None):
        opts += ["--color-dpi", str(args.color_dpi)]
    if getattr(args, "verify", False):
        opts += ["--verify", "--verify-threshold", str(args.verify_threshold)]
    return opts


def compress_to(exe: str, src: str, dst: str, opts=None, verbose=False) -> int:
    """Compress src to dst, keeping the compressed copy only if it's under
    COMPRESS_WORTHWHILE_PERCENT of the cleaned source's size. Returns the size staged at dst; raises on failure.

    Compressing loses detail, so it has to save enough to be worth it, and
    pdfCompress can even make a file bigger (an Acrobat Distiller PDF is often
    already compact). The fallback is the cleaned source (decrypted, empty form dropped), never the
    raw file, which may still be encrypted.

    Written to a temp directory and moved into place, for two reasons: the
    compressor drops a `<stem>_work/` scratch directory beside its output, which
    has no business in the library tree (and which `_prune_empty_dirs` would
    then walk), and a crash or a kill partway through must not leave a truncated
    PDF sitting at OutputPath looking like a finished one.

    The source is copied in under a plain name too, because pdfcompress treats
    its input as a glob pattern: `Pronea 600i [6i].pdf` reads as a character
    class, matches nothing, and fails with "No PDF files found". A copy costs a
    second against minutes of compression, and no filename can trip it. The
    copy is also where encryption and an empty form are removed — both break
    pdfCompress's page split/join (see pipeline/pdf_repair.py).
    """
    from pipeline import pdf_repair

    os.makedirs(os.path.dirname(dst), exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="pdfcompress-") as tmp:
        source = os.path.join(tmp, "source.pdf")
        changes = pdf_repair.prepare_for_compression(src, source)
        if changes:
            print(f"        source: {', '.join(changes)}")
        out = os.path.join(tmp, os.path.basename(dst))
        proc = subprocess.run([exe, source, "-o", out] + list(opts or []),
                              capture_output=not verbose, text=True)
        if proc.returncode != 0 or not os.path.isfile(out):
            detail = "see the output above"
            if not verbose:
                lines = ((proc.stderr or "") + (proc.stdout or "")).strip().splitlines()
                detail = lines[-1].strip() if lines else "no output produced"
            raise RuntimeError(detail)
        compressed, original = os.path.getsize(out), os.path.getsize(source)
        if compressed * 100 >= original * COMPRESS_WORTHWHILE_PERCENT:
            print(f"        compressing saved too little ({original:,} -> {compressed:,} "
                  f"bytes, {100 * compressed / original:.0f}%): keeping the original")
            out = source
        shutil.move(out, dst)
    return os.path.getsize(dst)


# --------------------------------------------------------------------------- #
# Internet Archive
# --------------------------------------------------------------------------- #

# IA identifiers are unique across the whole of archive.org, so a bare
# "nikon-f4-parts-list" could collide with a stranger's item. The prefix
# namespaces ours; the longest resulting id is ~69 chars, inside IA's 100 limit.
IA_ID_PREFIX = "repaircameras-"
# "opensource" is Community Texts — the default for mediatype=texts without
# curator rights. Change here if a dedicated collection is ever granted.
IA_COLLECTION = "opensource"
IA_MEDIATYPE = "texts"
# No link back to repaircameras.org is written into the IA metadata. The site will
# carry the link to the Archive instead, once that direction is settled — see the
# note in CLAUDE.md before adding one back.
IA_DETAILS = "https://archive.org/details/{id}"


def archive_url(identifier: str) -> str:
    """The item URL. Derived, never stored — it's ArchiveId with a prefix, so a
    column for it would just be a second copy that can fall out of sync."""
    return IA_DETAILS.format(id=identifier) if identifier else ""
# The direct file, for when a link needs to resolve straight to the PDF:
IA_DOWNLOAD = "https://archive.org/download/{id}/{name}"


def build_archive_id(row: dict) -> str:
    stem = os.path.basename(strip_output_root(row.get("PublishedPath"))
                            or strip_output_root(row.get("OutputPath")))
    stem = re.sub(r"\.pdf$", "", stem, flags=re.I)
    return IA_ID_PREFIX + norm(stem) if stem else ""


def build_ia_metadata(row: dict) -> dict:
    # "repaircameras.org" is a useful search keyword but a nonsense subject term,
    # so it's dropped here.
    subjects = [k.strip() for k in (row.get("Keywords") or "").split(",")
                if k.strip() and k.strip().lower() != SITE_KEYWORD]
    md = {
        "mediatype": IA_MEDIATYPE,
        "collection": IA_COLLECTION,
        "title": (row.get("Title") or "").strip(),
        "description": (row.get("Description") or "").strip(),
        "creator": (row.get("Author") or "").strip(),
        "subject": subjects,
        "language": "eng",
        # Custom fields, all lowercase to match IA's own key convention (title,
        # creator, mediatype…) — and IA lowercases keys on storage anyway. These
        # give each facet its own queryable field rather than leaving them all
        # flattened into `subject`.
        "manufacturer": row_product(row)[0],
        "model": row_product(row)[1],
        "producttype": row_product(row)[2],
        # The DocType's display name ("Article", "Service Manual"). The series is
        # a field of its own, so it isn't repeated here.
        "documenttype": doctype_display((row.get("DocType") or "").strip()) if row.get("DocType") else "",
        "series": SERIES_DISPLAY.get((row.get("Series") or "").strip(), ""),
        # Same value as `creator` above. `creator` is IA's standard attribution
        # field and is what the item page and search results display; `author`
        # is ours, so the whole facet set is queryable under our own names.
        "author": (row.get("Author") or "").strip(),
    }
    issue = (row.get("IssueDate") or "").strip()
    if issue:
        # IA parses and displays `date`, so it gets the machine-readable form
        # ("1975-09") where one can be derived; free text falls through as-is
        # rather than being dropped.
        md["date"] = issue_date_iso(issue) or issue
    # Blank values are dropped rather than uploaded as empty fields.
    return {k: v for k, v in md.items() if v}


def ia_credentials_ok():
    """(ok, message). Checked once up front so a batch can't die halfway in."""
    try:
        from internetarchive import get_session
    except ImportError:
        return False, "the `internetarchive` package isn't installed — run `uv sync`"
    try:
        session = get_session()
    except Exception as exc:                            # noqa: BLE001
        return False, f"could not start an Internet Archive session: {exc}"
    if not getattr(session, "access_key", None):
        return False, ("no Internet Archive credentials. Get IAS3 keys from "
                       "https://archive.org/account/s3.php and run `ia configure` "
                       "(writes ~/.config/internetarchive/ia.ini).")
    return True, ""


IA_S3_ENDPOINT = "https://s3.us.archive.org"
# IAS3 puts derive tasks from ordinary uploads on the bulk queue at priority -6,
# which has run days behind. This documented header asks for the interactive
# queue instead. The library exposes no priority argument on the upload path, so
# it goes in as a raw header.
#
# IA's warning, and it matters here: "Do not perform multiple transactions on
# items with mixed settings for x-archive-interactive-priority. Doing so can
# result in reordering of the application of requests to the item state." So this
# is applied to uploads ONLY. Corrections (pipeline/archive.py) deliberately don't set it,
# because those items may still have a bulk-priority derive queued, and an
# interactive metadata write could overtake it.
IA_UPLOAD_HEADERS = {"x-archive-interactive-priority": "1"}
IA_RATE_POLL = 30          # how often to re-check when IA says we're over limit
IA_RATE_MAX_WAIT = 1800    # give up waiting after this long and stop the batch


def ia_rate_status(identifier: str = "") -> dict:
    """IA's own view of our rate limits: over_limit, plus a `detail` block with
    the ration levels, queue depths and a limit_reason string when throttled.
    This is the only rate information IA exposes — note it reports *whether*
    we're limited, never *how long* for."""
    from internetarchive import get_session

    session = get_session()
    try:
        resp = session.get(IA_S3_ENDPOINT,
                           params={"check_limit": 1,
                                   "accesskey": session.access_key,
                                   "bucket": identifier or ""},
                           timeout=20)
        return resp.json()
    except Exception:                                   # noqa: BLE001
        return {}


def wait_for_ia_capacity(identifier: str = "", max_wait: int = IA_RATE_MAX_WAIT) -> bool:
    """Block while IA reports us over limit. True if clear to upload."""
    waited = 0
    while True:
        status = ia_rate_status(identifier)
        if not status or not status.get("over_limit"):
            return True
        detail = status.get("detail", {}) or {}
        reason = detail.get("limit_reason") or "over limit"
        if waited >= max_wait:
            print(f"        still rate-limited after {waited}s ({reason}) — giving up")
            return False
        print(f"        IA rate-limited ({reason}); waiting {IA_RATE_POLL}s "
              f"[{waited}s so far]")
        time.sleep(IA_RATE_POLL)
        waited += IA_RATE_POLL


def upload_to_archive(path: str, identifier: str, metadata: dict):
    """Upload one tagged PDF as its own IA item. Returns the details URL.
    Raises on failure — the caller reports and moves to the next row.

    Deliberately does NOT check that the item lists the file afterwards: IA
    queues uploads for derive/index and the file may not appear in the item
    listing for an hour or more, so that check fails on perfectly good uploads.
    What IS checked here is integrity at the point of transfer — verify=True
    sends a Content-MD5 header, so IAS3 itself compares the bytes it received
    against our checksum and errors if they differ. A 200 back therefore means
    "the Archive has these exact bytes". Whether it has finished indexing them
    is a separate question, answered later by process's check stage.
    """
    from internetarchive import upload

    # retries/retries_sleep only cover ordinary 503 SlowDown responses. The
    # library checks the body for "appears to be spam" and breaks out of its
    # retry loop immediately when it sees it, so that error is a hard failure
    # here no matter how many retries are configured — the only defence is not
    # tripping it, hence the pacing in cmd_process.
    remote_name = os.path.basename(path)
    responses = upload(identifier, files={remote_name: path}, metadata=metadata,
                       headers=dict(IA_UPLOAD_HEADERS),
                       retries=3, retries_sleep=10, verbose=False,
                       verify=True, validate_identifier=True)
    for resp in responses:
        if resp is None:
            continue
        if resp.status_code != 200:
            raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:300]}")
    return IA_DETAILS.format(id=identifier)


# IA's own auto-generated item thumbnail. It's produced by the derive pipeline
# and shows up in the item's file listing, so checking for it costs no extra
# request — https://archive.org/download/<identifier>/__ia_thumb.jpg
IA_THUMB = "__ia_thumb.jpg"


def verify_archive_row(row: dict, identifier: str = ""):
    """(status, detail, has_thumbnail) for one uploaded row. Status is one of:
    "indexed"  — the item exists and lists our file
    "pending"  — the item exists but the file hasn't appeared yet (normal for
                 up to an hour or so after upload; check again later)
    "misnamed" — the item holds a PDF, but not under the row's name
    "missing"  — the item doesn't exist at all, which after a decent wait means
                 the upload did not stick and the row should be re-uploaded

    The thumbnail is reported independently: IA derives it separately, and
    typically later, so a file can be indexed with no thumbnail yet.
    """
    from internetarchive import get_item

    identifier = identifier or (row.get("ArchiveId") or "").strip()
    item = get_item(identifier)
    if not item.exists:
        return "missing", f"no such item: {identifier}", False
    want = os.path.basename(strip_output_root(row.get("OutputPath")))
    files = {f.get("name"): f for f in item.files}
    has_thumb = IA_THUMB in files
    if want not in files:
        others = [n for n, f in files.items()
                  if f.get("source") == "original" and str(n).lower().endswith(".pdf")]
        if others:
            return ("misnamed", f"the item holds {', '.join(others)}, not {want}: correct "
                                "the row to rename its PDF after the item", has_thumb)
        return ("pending",
                f"item exists, {want} not listed yet ({len(files)} file(s))",
                has_thumb)
    remote_size = int(files[want].get("size") or 0)
    local = resolve_output_path(row)
    if os.path.isfile(local):
        local_size = os.path.getsize(local)
        if remote_size and remote_size != local_size:
            return ("pending",
                    f"size mismatch: local {local_size} vs remote "
                    f"{remote_size} — may still be settling", has_thumb)
    return "indexed", f"{want} ({remote_size} bytes)", has_thumb


def index_staged_files():
    """lowercased basename -> [paths relative to PROCESSED], across the tree.

    Keyed case-insensitively so a file whose only error is its capitalisation
    is still found and renamed — otherwise `Fuji-…​.pdf` and `fuji-…​.pdf` look
    like different files and the rename is silently skipped.
    """
    found = {}
    for dirpath, _dirs, files in os.walk(PROCESSED):
        for fn in files:
            if fn.lower().endswith(".pdf"):
                rel = os.path.relpath(os.path.join(dirpath, fn), PROCESSED)
                found.setdefault(fn.lower(), []).append(rel)
    return found


def _prune_empty_dirs(root):
    removed = 0
    # topdown=False is load-bearing: children must be removed before their parent
    # can be seen as empty. Don't wrap this in sorted() — that reorders the walk
    # alphabetically and the parent gets tried first, while it's still occupied.
    for dirpath, _dirs, _files in os.walk(root, topdown=False):
        if dirpath == root:
            continue
        try:
            os.rmdir(dirpath)          # only succeeds when already empty
            removed += 1
        except OSError:
            pass
    return removed


def reconcile_output_paths(rows, dry_run=False):
    """Recompute OutputPath on frozen rows and move any staged file to match.

    Needed because OutputPath is derived from DocType and the headline product's
    type and make,
    but derivation only reaches rows in `new` — so a correction to a `ready` row
    leaves its path pointing at the old classification (files stranded under
    `_unclassified/`, or under `lenses/` when they're cameras).

    Updating the cell alone isn't enough: the staged PDF would stay where nothing
    looks for it again, and the check stage's size check silently skips rows whose
    local file is missing, so the drift would never be reported.

    The file is located by BASENAME across the whole tree rather than assumed to
    sit at the old OutputPath, so a file already moved by hand is still found.
    Only `ready` rows are reconciled: they're the frozen rows still to be
    uploaded. A row on IA's OutputPath records the name in its item (see
    pipeline/rename.py), and a set-aside row is never uploaded — a duplicate
    shares its file name with the copy it duplicates, so reconciling it would
    carry off that row's staged file. For the same reason a staged file that is
    another row's OutputPath is never moved.

    Returns (paths_changed, files_moved, failures).
    """
    staged = index_staged_files()
    ambiguous = {k: v for k, v in staged.items() if len(v) > 1}
    if ambiguous:
        print(f"      warning: {len(ambiguous)} basename(s) appear more than once "
              "under processed-files/; leaving those alone:")
        for k, v in list(ambiguous.items())[:5]:
            print(f"        {k} -> {v}")

    owned = {}
    for row in rows:
        path = strip_output_root(row.get("OutputPath")).lower()
        if path:
            owned.setdefault(path, set()).add(row.get("FileID"))

    changed = moved = failed = 0
    for row in rows:
        if row.get("State") != "ready" or (row.get("ArchiveId") or "").strip():
            continue
        new = build_output_path(row)
        if (row.get("OutputPath") or "").strip() != new:
            if not dry_run:
                row["OutputPath"] = new
            changed += 1

        where = staged.get(os.path.basename(new).lower())
        if not where or len(where) > 1 or where[0] == new:
            continue
        if owned.get(where[0].lower(), set()) - {row.get("FileID")}:
            continue                    # another row's staged file
        moved += 1
        if dry_run:
            continue
        src = os.path.join(PROCESSED, where[0])
        dst = os.path.join(PROCESSED, new)
        try:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            if os.path.exists(dst):
                # macOS is case-insensitive, so a rename that only changes case
                # looks like the target already existing. samefile() tells the two
                # apart; a genuine collision is still an error.
                if not os.path.samefile(src, dst):
                    raise FileExistsError(dst)
                tmp = dst + ".renaming"
                os.replace(src, tmp)
                os.replace(tmp, dst)
            else:
                os.replace(src, dst)
        except OSError as exc:
            print(f"      move FAILED {where[0]}: {exc}")
            moved -= 1
            failed += 1
    if moved and not dry_run:
        _prune_empty_dirs(PROCESSED)
    return changed, moved, failed


def cmd_process(args):
    """See pipeline/ — kept out of this file, which is long enough."""
    import pipeline
    return pipeline.run(args)


# Fields this script used to write and no longer does. They're cleared on the
# item when found, otherwise a renamed field lingers on IA forever.
IA_RETIRED_FIELDS = ("cameramanufacturer", "cameramodel", "originalurl", "source")


def cmd_archive_status(args):
    ok, why = ia_credentials_ok()
    if not ok:
        print(f"archive-status: {why}")
        return
    status = ia_rate_status()
    if not status:
        print("archive-status: no response from IA-S3.")
        return
    detail = status.get("detail", {}) or {}
    print(f"over_limit        : {status.get('over_limit')}"
          f"{'   <-- uploads will be refused' if status.get('over_limit') else ''}")
    print(f"limit_reason      : {detail.get('limit_reason') or '(none)'}")
    print(f"rationing_engaged : {detail.get('rationing_engaged')}")
    for k in ("accesskey_ration", "accesskey_tasks_queued", "bucket_ration",
              "bucket_tasks_queued", "total_tasks_queued", "total_global_limit"):
        if k in detail:
            print(f"{k:18s}: {detail[k]}")
    print()
    print("Note: IA reports WHETHER we're limited, never for how long — there is no")
    print("Retry-After or equivalent. A 'appears to be spam' rejection is separate")
    print("from this limiter and won't necessarily show up here; the only defence")
    print("against it is uploading fewer items in a burst -- use --limit.")


# --------------------------------------------------------------------------- #

def identify_arguments(parser):
    import identify                     # imports this module, so not at top level
    identify.add_arguments(parser)


def cmd_identify(args):
    """See identify.py — kept out of this file, which is long enough."""
    import identify
    return identify.run(args)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    ps = sub.add_parser("scan",
                        help="run 1: register new files, identify key columns, derive the rest")
    ps.add_argument("--force-refresh", action="store_true",
                    help="re-identify key columns on still-'new' rows (overwrites values identified before)")
    ps.add_argument("--no-prune", action="store_true",
                    help="don't drop rows whose file has left incoming/ (just report them)")
    ps.add_argument("--no-fingerprint", action="store_true",
                    help="skip the perceptual fingerprint + content-dedup pass "
                         "(faster; no first-page rendering)")
    ps.add_argument("--settle-duplicates", action="store_true",
                    help="set aside new/guessed rows that are certain duplicates (same scan, "
                         "page by page, per page-duplicates.json), keeping one copy of each")
    ps.add_argument("--prefer", action="append", metavar="FOLDER",
                    help="with --settle-duplicates: keep the copy under this raw-files/ folder "
                         "(e.g. oleson-tech-notes) over unreviewed copies elsewhere; repeat "
                         "for more, highest priority first. On-Archive and ready rows still win")
    ps.add_argument("--dry-run", action="store_true",
                    help="do everything but write library.json (pair with --settle-duplicates "
                         "to see what it would set aside)")
    ps.add_argument("--backup", action="store_true",
                    help="back library.json up to library-backups/ first, as process does "
                         "(the app's Scan for new files button passes it)")
    ps.add_argument("--status-lines", action="store_true",
                    help="also print machine-readable @@status lines (the app's Scan for "
                         "new files button uses them)")
    ps.set_defaults(func=cmd_scan)

    prc = sub.add_parser("recompute",
                         help="rebuild the derived columns on rows ticked "
                              "Recompute, whatever their State")
    prc.add_argument("--cols",
                     help="comma-separated derived columns to rebuild "
                          f"(default: all — {', '.join(c for c, _ in DERIVERS)})")
    prc.add_argument("--only", help="substring filter on RawPath / Title")
    prc.add_argument("--force-refresh", action="store_true",
                     help="re-identify the key columns even where they're already "
                          "filled in, not just blanks (ticked rows only)")
    prc.add_argument("--dry-run", action="store_true",
                     help="show what would change; leaves the ticks in place")
    prc.add_argument("--verbose", action="store_true",
                     help="also list ticked rows that came out unchanged")
    prc.set_defaults(func=cmd_recompute)

    pp = sub.add_parser("process",
                        help="move every row as far as it can go: scan, upload ready "
                             "rows, link them on the site, and check IA lists "
                             "what's published")
    pp.add_argument("--repo",
                    help="path to the repaircameras.org checkout (default: repo_path "
                         "in config.json)")
    pp.add_argument("--no-scan", action="store_true",
                    help="don't scan raw-files/ first")
    pp.add_argument("--no-fingerprint", action="store_true",
                    help="scan without the fingerprint pass (faster on a big batch "
                         "of new files)")
    pp.add_argument("--skip-upload", action="store_true",
                    help="stop after copy+tag: nothing sent to or read from the "
                         "Internet Archive, and nothing linked")
    pp.add_argument("--covers", action="store_true",
                    help="only make the covers (first-page pictures) published "
                         "documents lack: no scan, nothing sent, library.json untouched")
    pp.add_argument("--pdfs", metavar="DIR",
                    help="with --covers: read the staged PDFs from this processed-files/ "
                         "folder, such as another checkout's (it isn't changed)")
    pp.add_argument("--no-upload", action="store_true",
                    help="skip the upload stage: ready rows stay ready, while corrections, "
                         "the check, linking and --rederive run as usual (for when IA is "
                         "throttling uploads)")
    pp.add_argument("--force-upload", action="store_true",
                    help="re-upload rows that are already on the Internet Archive "
                         "(use with --only)")
    pp.add_argument("--replace-poor", action="store_true",
                    help="only replace published PDFs much coarser than their raw files: "
                         "compress the raw file again and upload it over the old one. Use "
                         "--dry-run to list them, --limit N or --only for a few, "
                         "--skip-upload to stop once the new copies are made")
    pp.add_argument("--below-dpi", type=int, metavar="DPI",
                    help="with --replace-poor: look at scans published at this resolution "
                         "or less (default 130)")
    pp.add_argument("--originals", action="store_true",
                    help="with --replace-poor: instead, find published PDFs that compressing "
                         "made little smaller but coarser, or that lost their text, page "
                         "shapes or page order, and upload the raw file itself")
    pp.add_argument("--different-scan", action="store_true",
                    help="with --replace-poor --only: replace it even though the raw file "
                         "isn't the scan that was published (check it's the same document)")
    pp.add_argument("--adopt", action="store_true",
                    help="before uploading, check whether ready rows are already on "
                         "IA and record their ArchiveId if so (recovers uploads that "
                         "never got written to the library)")
    pp.add_argument("--rederive", action="store_true",
                    help="with --only: re-submit IA's derive for those items, if they "
                         "have no thumbnail and nothing queued (for an online reader "
                         "that never appears)")
    pp.add_argument("--allow-incomplete", action="store_true",
                    help="upload rows even if they're missing required metadata "
                         f"({', '.join(REQUIRED_FOR_PROCESS)}; a journal issue "
                         f"needs only {', '.join(REQUIRED_FOR_PUBLICATION_ISSUE)})")
    pp.add_argument("--only",
                    help="only rows whose raw/published/output path or ArchiveId "
                         "contains this")
    pp.add_argument("--limit", type=int, help="upload at most N rows")
    pp.add_argument("--dry-run", action="store_true",
                    help="report what would happen without writing anything")
    pp.add_argument("--status-lines", action="store_true",
                    help="also print machine-readable @@status lines (the app's "
                         "Process Files button uses them)")
    pp.add_argument("--no-compress", action="store_true",
                    help="skip rows that would need compressing, instead of "
                         "spending minutes each on them")
    pp.add_argument("--grayscale", action="store_true",
                    help="compression: convert colour pages to grayscale (much "
                         "smaller, irreversible — try one file first)")
    pp.add_argument("--mono-dpi", type=int, default=COMPRESS_MONO_DPI,
                    help=f"compression: DPI for bilevel pages (default {COMPRESS_MONO_DPI}; "
                         "600 roughly doubles the output for little visible gain)")
    pp.add_argument("--color-dpi", type=int, default=COMPRESS_COLOR_DPI,
                    help=f"compression: DPI for colour/grayscale pages (default "
                         f"{COMPRESS_COLOR_DPI}; 150 is screen resolution, 300 is no "
                         "downsample at all)")
    pp.add_argument("--verify-compression", action="store_true", dest="verify",
                    help="compression: render both copies and compare them before "
                         "the compressed one is kept")
    pp.add_argument("--verify-threshold", type=float, default=0.95,
                    help="similarity required by --verify-compression (default 0.95)")
    pp.add_argument("--verbose", action="store_true",
                    help="stream pdfcompress's own output instead of capturing it")
    pp.set_defaults(func=cmd_process)

    pas = sub.add_parser("archive-status",
                         help="show IA's current rate-limit view for this account")
    pas.set_defaults(func=cmd_archive_status)

    pi = sub.add_parser("identify",
                        help="Claude's identification of new rows: list work, print "
                             "the agents' brief, or write one row's answer "
                             "(State -> guessed). Driven by the /identify skill")
    identify_arguments(pi)
    pi.set_defaults(func=cmd_identify)


    args = p.parse_args(argv)
    # Commands that can refuse to act return non-zero so a shell `&&` chain
    # stops. The rest return None, which is a clean exit.
    sys.exit(args.func(args) or 0)


if __name__ == "__main__":
    main()
