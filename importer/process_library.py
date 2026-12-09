#!/usr/bin/env python3
"""
process_library.py — build and maintain the camera-manual library (library.json).

Phased workflow (see --help):

  run 1   scan      Find PDFs anywhere under raw-files/ that aren't in the sheet yet,
                    add a row for each, GUESS the key columns, and DERIVE the
                    Title / Author / Description / Keywords / OutputPath from
                    them. State = "new". (You then review/correct by hand and
                    set the row to "ready".)

  run 2   process   Moves every row as far as it can go (see pipeline/): scans,
                    then ready -> uploaded (compress, tag, upload to IA) ->
                    archived (IA has made the thumbnail) -> processed (the
                    repaircameras.org site links to it). Re-run it until done.

Design notes:
  * library.json is the source of truth. Each file is keyed by FileID, a short
    SHA-256 of the raw bytes, so rows survive renames/moves and duplicates collapse.
  * Derivation is REACTIVE, not a one-shot pass. The derived columns are pure
    functions of the key columns, so every scan recomputes them: correct a
    Manufacturer by hand and the Author/Keywords/OutputPath follow on the next
    run. There is no separate "enrich" step; scan does it.
  * The State column is what decides ownership. Only "new" rows are touched;
    move a row to "ready" and scan leaves every one of its columns alone from
    then on. That is how you keep a hand-written Description or Keyword set.
  * `scan` is safe to re-run: it appends new files, fills BLANK guessed cells,
    and never overwrites anything you've typed in a key column. Use
    `scan --force-refresh` to re-guess the key columns on still-"new" rows
    (e.g. after improving the make/model taxonomy).
  * `scan` also reconciles: if you delete a file from incoming/, its row is
    dropped from the sheet (unless it's already on the Internet Archive — that
    row is the ledger of an archived file, so it's kept and flagged). Use --no-prune to
    preview what would be dropped without removing anything.
  * guess_make_model() is the ONLY piece that depends on the repaircameras.org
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
# Where the published PDFs live inside the repaircameras.org checkout. PublishedPath
# is relative to this, so <repo>/site/files/<PublishedPath> is the compressed source.
REPO_FILES_SUBDIR = os.path.join("site", "files")
# Camera pages: their frontmatter lists relatedFiles / relatedArchives, which is
# what has to be repointed when a PDF is replaced by an IA link.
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
    # key columns — guessed in run 1, you correct
    "ProductType", "DocType",
    # which publication or course a document belongs to (SPT Journal, Camera
    # Craftsman, National Camera…) — blank for most. DocType says what it is
    # (article, issue, lesson), Series whose it is.
    "Series",
    "Source", "Manufacturer", "Model",
    "IssueDate",
    # National Camera course lessons only (course_lessons.py): which lesson, which
    # part of it, and what it's about — the three things that tell 45 make-less
    # course files apart.
    "Lesson", "LessonPart", "LessonTitle",
    "CamerasCovered",
    # content you review and edit
    "Title", "Author", "Description",
    "NewFilename",
    # who wrote it, when the generated Author is wrong or blank — a guide or article
    # by a named person (AstroBaby, Dan Mitchell). Like NewFilename, a value here
    # wins over derivation and is never overwritten; blank means "generate it".
    "AuthorOverride",
    # The same say-so for the Title and Description, when the generated wording
    # doesn't fit the document ("(Russian)", "updates to…"). They never touch the
    # filename or the IA identifier — those come from the key columns/NewFilename.
    "TitleOverride", "DescriptionOverride",
    # --- script-owned tail, shaded grey ---------------------------------- #
    "Keywords", "OutputPath",
    # already live on repaircameras.org: the site-relative path of the published
    # copy, or blank if this file has never been published. Set by
    # backfill_from_lookup.py; non-blank means "don't re-publish, this is a reprocess".
    "PublishedPath",
    # written by `process` the moment an Internet Archive upload succeeds. Non-blank
    # ArchiveId is what makes re-runs skip a row instead of uploading it twice;
    # ArchiveUploaded is the date, so a stuck item's wait can be reported.
    # ArchiveVerified is the date `process` saw IA list the file (indexing takes
    # an hour or more). ArchiveThumbnail is the date IA's own __ia_thumb.jpg was
    # there — it derives separately from, and later than, the file listing.
    # State says where a row is; these dates are the record of when, and what a
    # corrected row is returned to once process has sent it (pipeline/archive.py).
    "ArchiveId", "ArchiveUploaded", "ArchiveVerified", "ArchiveThumbnail",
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
GUESSED_KEY_COLUMNS = ["ProductType", "DocType", "Series", "Source", "Manufacturer",
                       "Model", "IssueDate", "Lesson", "LessonPart", "LessonTitle",
                       "CamerasCovered"]

# Controlled vocabularies (the browser app offers these as dropdowns).
# new -> guessed -> ready -> uploaded -> archived -> processed is the path through
# the pipeline; `process` moves rows from ready on (pipeline/):
#   uploaded   — IA accepted the file (ArchiveId); waiting for it to be indexed
#                and to generate the thumbnail the site shows
#   archived   — the thumbnail is there; the next process run links it on the site
#   processed  — the site points at the IA copy. The published ledger.
#   corrected  — one of those three, edited in the app since (Reopen → Save).
#                `process` sends the changed metadata to IA (and the site's
#                descriptor) and returns it to where its dates say it was.
# Those four are ON_ARCHIVE_STATES: their metadata is on IA, so nothing
# re-derives them, scan and prune leave them alone, and the app edits them only
# as a correction. Only `process` sets uploaded/archived/processed.
# The rest are sidings: a row parked in one is never picked up, since scan only
# touches "new" and process only acts on "ready" onwards.
#   guessed    — Claude has identified it (`identify`); you review it in the app
#                and confirm it to "ready". Derived columns still follow edits,
#                but scan never re-guesses its key columns.
#   later      — parked to come back to. Treated like guessed (derived, never
#                re-guessed) so it's still live when you return, but identify
#                won't pick it up and it drops out of a "guessed" review queue.
#   error      — something is wrong with the file or the row
#   out-of-scope — a fine file that isn't a repair document: an owner's /
#                instruction manual, a brochure, a price list. Not published.
#   duplicate  — the same document is already covered by another row
#   multifile  — this PDF is several documents bound together. The original stays
#                on disk (so the row isn't pruned) and the pieces are ingested as
#                their own files from a separate folder under raw-files/, each
#                getting its own FileID and a single clean DocType.
STATES = ["new", "guessed", "later", "ready", "uploaded", "archived", "processed",
          "corrected", "error", "out-of-scope", "duplicate", "multifile"]
CORRECTED = "corrected"
ON_ARCHIVE_STATES = ("uploaded", "archived", "processed", CORRECTED)
# The Recompute tick. Blank means no, so the dropdown only has to offer the two
# words; anything a person might plausibly type for "yes" is accepted on read
# (see recompute_ticked) rather than silently ignored.
# The states whose derived columns scan recomputes on every run. "guessed" and
# "later" are here so an edit to a key column still reaches Title/OutputPath —
# but NOT in the guessing condition, so Claude's values are never re-guessed over.
DERIVED_STATES = ("new", "guessed", "later")
RECOMPUTE_VALUES = ["yes", "no"]
RECOMPUTE_TRUE = {"yes", "y", "true", "1", "x", "✓", "✔", "tick", "ticked"}
# What kind of equipment a document is about — one value per thing a repairer
# would look for, and the top level of the output path (build_output_path). The
# three camera types are separate values rather than a flag because of that path:
# it's what keeps a digital body's documents out of the film tree.
# guess_product_type() never returns digital-cameras: no filename signal separates
# it reliably, and that guesser is tuned for precision, so it's hand-set.
# Accessories carry their OWN name as Model (MD-3, SB-600) and the bodies they fit
# in CamerasCovered — Model = the body made titles and filenames collide with the
# body's own manual.
PRODUCT_TYPES = ["film-cameras", "digital-cameras", "cine-cameras", "lenses", "shutters",
                 "flashes", "meters", "camera-accessories", "projectors", "darkroom",
                 "scanners-printers", "tools"]
# Older values, mapped on read (normalise_legacy_values). "accessories" has no
# single successor — it was split six ways — so it's left as it is until each row
# is reclassified, and the app shows it as an unknown value.
LEGACY_PRODUCT_TYPES = {"cameras": "film-cameras"}
SOURCES = ["official", "third-party"]
CATEGORIES = ["manuals", "articles", "publications"]

# --------------------------------------------------------------------------- #
# Taxonomy: document types (from repaircameras.org tooling), in priority order
# --------------------------------------------------------------------------- #

# How documents are guessed from filenames: (key, display, [filename keywords],
# requires_issue_date), first match wins. A key is a DocType, or for a series'
# documents the old combined slug ("spt-article") that DOC_KEYS splits into
# DocType + Series. Every derivation table below is keyed the same way
# (doc_key()), which is what kept titles, paths and authors unchanged when the
# Series column was split out of DocType.
DOC_GUESS_TABLE = [
    # No keywords, like spt-journal: "ServiceNotes" alone is not enough, because
    # other publishers used the name too (Kodak-Supermatic-Shutter-USN-
    # ServiceNotes1950 is a US Navy document). guess_doctype() requires an SPT
    # marker alongside it, ahead of the table.
    ("spt-service-notes",     "SPT Service Notes",        [],                                                True),
    # Above service-manual and repair-manual on purpose: these are course files
    # named "repair-course-Lesson-8-…", so "repair" would claim all 43 of them,
    # and "repair-course-Lesson-9-compur-servicesheet.pdf" would go to "service".
    # A file naming a lesson is a lesson whatever else it mentions.
    # Was "lessons"; normalise_legacy_values() maps the old slug on read.
    ("national-camera-lessons", "National Camera Lesson", ["lesson"],                                        False),
    # A repairer's own notes on one camera (Rick Oleson's hand-drawn sheets):
    # informal, not the manufacturer's procedure. Above service-manual, whose
    # "service" would claim "service-notes". Only the hyphenated form counts —
    # a bare "ServiceNotes" is another publisher's series (see spt-service-notes).
    ("service-notes",         "Service Notes",            ["service-notes", "tech-notes", "technotes"],      False),
    # Above service-manual, whose "service" would claim "service bulletin".
    ("service-bulletin",      "Service Bulletin",         ["bulletin"],                                      False),
    ("service-manual",        "Service Manual",           ["service"],                                       False),
    ("national-camera-guide", "National Camera Guide",    ["national-camera-guide", "national_camera_guide"],False),
    # Both National Camera types must precede the bare "guide"/"article" entries,
    # whose keywords would otherwise claim them on the first match.
    ("national-camera-article", "National Camera Article", ["national-camera-article",
                                                            "national_camera_article"],  False),
    # "assembly" also catches "disassembly"; "cla" is the clean-lube-adjust
    # convention these third-party walkthroughs are named with.
    ("repair-guide",          "Repair Guide",             ["repair-guide", "repair_guide", "assembly",
                                                           "cla", "teardown", "removal"],                    False),
    ("repair-manual",         "Repair Manual",            ["repair"],                                        False),
    ("parts-list",            "Parts List",               ["parts", "part-list"],                            False),
    # Above the bare "guide", which would claim both.
    ("adjustment-guide",      "Adjustment Guide",         ["adjustment"],                                    False),
    ("installation-guide",    "Installation Guide",       ["installation"],                                  False),
    ("guide",                 "Guide",                    ["guide"],                                         False),
    ("article",               "Article",                  ["article"],                                       False),
    # wiring must be tested before exploded: the latter claims a bare "diagram".
    ("wiring-diagram",        "Wiring Diagram",           ["wiring"],                                        False),
    ("exploded-diagram",      "Exploded Diagram",         ["exploded", "explode", "diagram"],                False),
    # No keywords: a journal issue is identified by carrying an issue date
    # rather than a camera, which a keyword can't express. guess_doctype()
    # handles it ahead of the table.
    ("spt-journal",           "SPT Journal",              [],                                                True),
    ("spt-article",           "SPT Journal Article",      ["spt"],                                           False),
    ("ccm-article",           "Camera Craftsman Article", ["ccm-article", "camera-craftsman-article"],       False),
    ("ccm-issue",             "Camera Craftsman Issue",   ["ccm-issue", "camera-craftsman-issue"],           True),
]

# The series a document can belong to, and how each is written for people.
SERIES = ["spt-journal", "spt-service-notes", "camera-craftsman", "national-camera"]
SERIES_DISPLAY = {
    "spt-journal": "SPT Journal",
    "spt-service-notes": "SPT Service Notes",
    "camera-craftsman": "Camera Craftsman",
    "national-camera": "National Camera",
}
# The combined slugs DocType used to carry -> (DocType, Series). Read old rows
# through normalise_legacy_values(); derive through doc_key(), the way back.
DOC_KEYS = {
    "spt-service-notes":       ("issue",   "spt-service-notes"),
    "spt-journal":             ("issue",   "spt-journal"),
    "spt-article":             ("article", "spt-journal"),
    "ccm-issue":               ("issue",   "camera-craftsman"),
    "ccm-article":             ("article", "camera-craftsman"),
    "national-camera-lessons": ("lesson",  "national-camera"),
    "national-camera-guide":   ("guide",   "national-camera"),
    "national-camera-article": ("article", "national-camera"),
}
_KEY_OF = {pair: key for key, pair in DOC_KEYS.items()}


def doc_key(row: dict) -> str:
    """The row's document key: its DocType, or for a series document the combined
    slug the derivation tables use ("article" + "spt-journal" -> "spt-article").
    A lesson is the National Camera course's whatever Series says — the course
    is the only one there is."""
    dt = (row.get("DocType") or "").strip()
    if dt in DOC_KEYS:                       # an old row not yet normalised
        return dt
    series = (row.get("Series") or "").strip()
    key = _KEY_OF.get((dt, series))
    if key:
        return key
    if dt == "lesson":
        return "national-camera-lessons"
    return dt


def split_doc_key(key: str):
    """(DocType, Series) for a document key."""
    return DOC_KEYS.get(key, (key, ""))


# What DocType says: what the document *is*, whoever published it — the vocabulary
# the app and identify offer. (slug, display, keywords, requires_issue_date), the
# keywords and dates being the guess table's.
DOC_TYPES = ([t for t in DOC_GUESS_TABLE if t[0] not in DOC_KEYS]
             + [("lesson", "Lesson", ["lesson"], False),
                ("issue", "Issue", [], True)])
# Issue/article for a DocType alone (the app shows IssueDate for these).
ISSUE_DOC_TYPES = ["issue"]

# detailed DocType slug -> coarse Category (folder level). Anything not listed
# here that is a publication type is handled separately below.
CATEGORY_MAP = {
    "service-manual": "manuals", "repair-manual": "manuals", "parts-list": "manuals",
    "exploded-diagram": "manuals", "wiring-diagram": "manuals",
    "national-camera-guide": "manuals",
    # Formal course material rather than a written piece about a camera, which is
    # the line this map draws — so it sits with national-camera-guide, not with
    # the "guide"/"article" types.
    "national-camera-lessons": "manuals",
    "national-camera-article": "articles",
    "article": "articles", "repair-guide": "articles", "guide": "articles",
    # Written by a named repairer, like a repair guide — so no default Author;
    # AuthorOverride names them.
    "service-notes": "articles",
    # The manufacturer's own sheets, like a service manual.
    "service-bulletin": "manuals", "adjustment-guide": "manuals",
    # Fitting instructions (a replacement focusing screen, a seal kit) — usually
    # the kit's maker, not the camera's, so third-party like a guide.
    "installation-guide": "articles",
}
# publication DocTypes -> publication title (top-level folder under publications/)
PUBLICATION_TITLE = {
    "spt-journal": "spt-journal", "spt-article": "spt-journal",
    # SPT published two periodicals, and Service Notes deliberately shares the
    # SPT folder rather than getting its own: the filename stem leads with the
    # issue date and then names the series, so the two sort together by date,
    # which is how you actually browse a run of a journal.
    "spt-service-notes": "spt-journal",
    "ccm-article": "camera-craftsman-magazine",
    "ccm-issue": "camera-craftsman-magazine",
}
# The issue DocTypes — a whole number of the periodical. Everything else in
# PUBLICATION_TITLE is an article *inside* one. This is the split the titles,
# descriptions and filenames hang off, and it's the DocType that decides it:
# earlier this keyed off whether IssueDate was set, which got it wrong for the
# two dated issues that also name the camera they cover.
PUBLICATION_ISSUE_TYPES = {"spt-journal", "spt-service-notes", "ccm-issue"}
# ...and how to render that slug for humans (Author column). Title-casing the
# slug would give "Spt Journal".
PUBLICATION_DISPLAY = {
    "spt-journal": "SPT Journal",
    "camera-craftsman-magazine": "Camera Craftsman",
}
# The *series* a row belongs to, keyed by DocType rather than by publication
# slug, because two series can share one folder: spt-journal and
# spt-service-notes both live under publications/spt-journal/ but must never be
# titled the same. (name, slug, prose) — prose carries its own article word, so
# the description reads "of the SPT Journal" but "of SPT Service Notes".
PUBLICATION_SERIES = {
    "spt-journal":       ("SPT Journal",       "spt-journal",       "the SPT Journal"),
    "spt-service-notes": ("SPT Service Notes", "spt-service-notes", "SPT Service Notes"),
    "ccm-issue":         ("Camera Craftsman",  "camera-craftsman",  "Camera Craftsman"),
}


def publication_series(row: dict):
    """(name, slug, prose) for the row's series, falling back to the folder's
    display name for a DocType with no entry of its own."""
    dt = doc_key(row)
    if dt in PUBLICATION_SERIES:
        return PUBLICATION_SERIES[dt]
    pub = PUBLICATION_TITLE.get(dt, "")
    name = publication_display(pub)
    return name, pub, name
# A publication DocType is one of two quite different things, and the split is
# what the title and description hang off: an *article about a camera*, or a
# whole *issue* of the journal. These are the article types; anything else in
# PUBLICATION_TITLE (spt-journal, ccm-issue) is an issue.
#
# The suffix is deliberately shorter than the DOC_TYPES display name ("SPT
# Article", not "SPT Journal Article") because that is the convention the
# hand-written titles already use — so regenerating a published row reproduces
# what is there instead of rewriting 60-odd of them.
PUBLICATION_ARTICLE_SUFFIX = {
    "spt-article": "SPT Article",
    "ccm-article": "CCM Article",
}
# How the description names the journal in prose. Longer than
# PUBLICATION_DISPLAY, again matching the imported descriptions: the Author
# column reads "Camera Craftsman", the sentence reads "Camera Craftsman
# Magazine article on the Minox B".
PUBLICATION_PROSE = {
    "spt-journal": "SPT Journal",
    "camera-craftsman-magazine": "Camera Craftsman Magazine",
}

# --------------------------------------------------------------------------- #
# Guessing helpers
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


def guess_doctype(name: str):
    """(DocType, Series, requires_issue_date) guessed from a filename."""
    key, needs_date = guess_doc_key(name)
    return (*split_doc_key(key), needs_date)


def guess_doc_key(name: str):
    """Return (document key, requires_issue_date) by first keyword match in
    priority order (see DOC_GUESS_TABLE)."""
    n = norm(name)
    # SPT files come in three kinds, settled here rather than by the keyword
    # table: "spt" alone would be claimed by spt-article, "servicenotes" alone
    # by service-manual, and a whole journal issue is marked by carrying an
    # issue date instead of a camera — which is not a word a keyword can match.
    # Both require SPT as a *token*, so another publisher's service notes and
    # anything merely containing the letters are left alone.
    if "spt" in n.split("-"):
        if "servicenotes" in n.replace("-", ""):
            return "spt-service-notes", True
        if guess_issue_date(name):
            return "spt-journal", True
    for slug, _disp, kws, needs_date in DOC_GUESS_TABLE:
        for kw in kws:
            if norm(kw) in n:
                return slug, needs_date
    return "", False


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


def guess_issue_date(name: str, year_only_ok: bool = False) -> str:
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


def guess_source(slug: str) -> str:
    cat = doctype_to_category(slug)
    if cat == "manuals":
        return "official"
    if cat in ("articles", "publications"):
        return "third-party"
    return ""


# Filename signals for guess_product_type(), tried in order — the first type with a
# match wins, so the more specific word goes first: "flashmeter" is a meter before
# "flash" can claim it, a "shutter tester" is a tool before "shutter" claims it,
# and Kodak's "Flash Supermatic" is a shutter before "flash" claims it. Not
# "stylus": Epson's printers carry "epson" anyway, and Olympus made Stylus cameras.
# Each is a regex over the lower-cased name with separators turned into "-".
PRODUCT_TYPE_HINTS = [
    ("tools",              r"collimator|shutter-?tester|tester"),
    ("meters",             r"(light|flash|spot|exposure)-?meter|meter(s)?\b|lunasix|luna-?pro|"
                           r"sekonic|gossen"),
    ("shutters",           r"shutter|compur|prontor|copal|seikosha"),
    ("flashes",            r"flash|strobe|strobonar|speedlite|speedlight|sunpak|\bmetz\b|"
                           r"monolite|bowens|godox|\bt32\b|\bf280\b|\bsb-?\d"),
    ("projectors",         r"projector|kodascope|carousel|ektagraphic|pageant|slide-?viewer"),
    ("darkroom",           r"enlarger|darkroom|\bjobo\b|processor|multigrade"),
    ("scanners-printers",  r"scanner|coolscan|printer|\bepson\b|minilab"),
    ("cine-cameras",       r"super-?8|single-?8|\bcine\b|movie|bolex|beaulieu|camcorder"),
    ("camera-accessories", r"winder|motor-?drive|bellows|grip|data-?back|intervalometer|"
                           r"photomic|prism-?finder"),
]
LENS_HINTS = [
    "lens", "lenses", "nikkor", "fujinon", "rokkor", "zuiko", "sekor",
    "biotar", "sonnar", "planar", "tessar", "summicron", "summilux", "elmar",
    "distagon", "zoom", "telephoto", "fisheye",
]


def guess_product_type(name: str) -> str:
    n = re.sub(r"[\s_]+", "-", name.lower())
    for ptype, pattern in PRODUCT_TYPE_HINTS:
        if re.search(pattern, n):
            return ptype
    if re.search(r"\d+\s*-?\s*\d*\s*mm", n) or any(h in n for h in LENS_HINTS):
        return "lenses"
    return "film-cameras"


# ---- The one taxonomy-dependent function ---------------------------------- #
# Make/model guessing driven by the repaircameras.org taxonomy, baked into
# taxonomy.json next to this script (make/model pairs from every camera page's
# frontmatter). Rebuild it with:  process_library.py rebuild-taxonomy --site <path>
#
# Matching strategy, tuned for PRECISION over recall (a wrong guess costs Ben a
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

TAXONOMY_PATH = os.path.join(MANUALS_ROOT, "taxonomy.json")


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
    """Loaded once, reused for every guess."""

    def __init__(self, path: str):
        self.ok = False
        self.man_terms = {}       # lowercase term -> canonical make
        self.models_by_make = {}  # make -> [(display, regex, alnum_len)]
        self.all_models = []      # (make, display, regex, alnum_len, has_digit)
        if not os.path.exists(path):
            return
        try:
            data = json.load(open(path, encoding="utf-8"))
        except Exception:
            return
        pairs = data.get("pairs", [])
        makes = sorted({m for m, _ in pairs})
        for m in makes:
            self.man_terms[m.lower()] = m
        for alias, canon in (data.get("aliases") or {}).items():
            self.man_terms[alias.lower()] = canon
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
    global _TAXONOMY
    if _TAXONOMY is None:
        _TAXONOMY = Taxonomy(TAXONOMY_PATH)
    return _TAXONOMY


def guess_make_model(name: str, path: str):
    """Return (manufacturer, model) using the repaircameras.org taxonomy."""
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


def rebuild_taxonomy(site_root: str, out_path: str = TAXONOMY_PATH) -> int:
    """Regenerate taxonomy.json from repaircameras.org camera frontmatter."""
    cameras_dir = os.path.join(site_root, "site", "cameras")
    if not os.path.isdir(cameras_dir):
        cameras_dir = site_root  # allow pointing directly at the cameras dir
    pairs = []
    for dp, _dn, fns in os.walk(cameras_dir):
        for f in fns:
            if not f.endswith(".md") or f == "index.md":
                continue
            txt = open(os.path.join(dp, f), encoding="utf-8", errors="ignore").read()
            man = re.search(r"^manufacturer:\s*(.+)$", txt, re.M)
            mod = re.search(r"^model:\s*(.+)$", txt, re.M)
            if man and mod:
                pairs.append([man.group(1).strip(), mod.group(1).strip()])
    existing_aliases = {}
    if os.path.exists(out_path):
        try:
            existing_aliases = json.load(open(out_path, encoding="utf-8")).get("aliases", {})
        except Exception:
            pass
    data = {
        "_comment": "Camera make/model taxonomy from repaircameras.org frontmatter. "
                    "Regenerate: process_library.py rebuild-taxonomy --site <path>",
        "aliases": existing_aliases or {
            "voigtlander": "Voigtländer", "voigtländer": "Voigtländer",
            "fujica": "Fuji", "fujifilm": "Fuji", "fuji": "Fuji",
            "koni omega": "Koni Omega", "koniomega": "Koni Omega",
            "zeiss ikon": "Zeiss Ikon", "zeissikon": "Zeiss Ikon",
            "nikkormat": "Nikon", "nikkorex": "Nikon", "nikonos": "Nikon",
        },
        "pairs": pairs,
    }
    json.dump(data, open(out_path, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    return len(pairs)


# --------------------------------------------------------------------------- #
# Enrichment (run 2)
# --------------------------------------------------------------------------- #

def sanitize_component(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "-", deaccent(s)).strip("-")


SITE_KEYWORD = "repaircameras.org"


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
    parts = _make_model_pair(row.get("Manufacturer"), row.get("Model"))
    # A lesson's ProductType is a leftover filename guess, not something it's
    # filed under — the course has a branch of its own.
    lesson = course_lessons.is_lesson(row)
    if lesson:
        parts.extend(course_lessons.keywords(row))
    for key in (("DocType",) if lesson else ("DocType", "ProductType")):
        v = doc_key(row) if key == "DocType" else (row.get(key) or "").strip()
        if v:
            parts.append(v)
    # expand "(make, model), (make, model)" pairs from CamerasCovered
    for mk, md in parse_cameras_covered(row.get("CamerasCovered", "")):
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


def publication_display(slug: str) -> str:
    return PUBLICATION_DISPLAY.get(slug, (slug or "").replace("-", " ").title())


# DocTypes whose author is fixed by what they are, whatever camera they're about.
# National Camera wrote its guides, articles and repair course (lessons); the
# camera's maker didn't. The published National Camera articles already say so.
DOCTYPE_AUTHORS = {
    "national-camera-guide": "National Camera",
    "national-camera-article": "National Camera",
    "national-camera-lessons": "National Camera",
}


def build_author(row: dict) -> str:
    """AuthorOverride when set. Otherwise: National Camera's documents are its own;
    manuals are authored by the manufacturer; publications by the journal.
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
        return (row.get("Manufacturer") or "").strip()
    return ""


def parse_cameras_covered(s: str):
    """Parse '(Nikon, F2), (Canon, AE-1)' -> [('Nikon','F2'), ('Canon','AE-1')]."""
    pairs = []
    for m in re.findall(r"\(([^)]*)\)", s or ""):
        bits = [b.strip() for b in m.split(",")]
        make = bits[0] if bits else ""
        model = bits[1] if len(bits) > 1 else ""
        if make or model:
            pairs.append((make, model))
    return pairs


def join_and(items) -> str:
    """['FR I', 'FR II'] -> 'FR I and FR II'; three or more get commas."""
    items = [i for i in items if i]
    if len(items) <= 1:
        return items[0] if items else ""
    return f"{', '.join(items[:-1])} and {items[-1]}"


def publication_subject(row: dict) -> str:
    """What a journal article is *about* — "Nikon FG". Blank for a whole issue,
    which is what tells the title and description builders which of the two they
    are looking at.

    Model "Various" is a sheet convention meaning "several bodies, listed in
    CamerasCovered", so the list is used rather than the literal word — without
    this the title reads "Yashica Various SPT Article".
    """
    make = (row.get("Manufacturer") or "").strip()
    model = (row.get("Model") or "").strip()
    if model.lower() == "various":
        model = join_and([md for _mk, md in
                          parse_cameras_covered(row.get("CamerasCovered", ""))])
    return " ".join(x for x in (make, model) if x).strip()


def is_publication_article(row: dict) -> bool:
    return doc_key(row) in PUBLICATION_ARTICLE_SUFFIX


def is_publication_issue(row: dict) -> bool:
    """A whole number of the periodical, as opposed to an article inside one."""
    return doc_key(row) in PUBLICATION_ISSUE_TYPES


def issue_covered(row: dict):
    """Every camera an issue carries an article on, as ["Nikon Nikkormat EL", …].

    An issue covers several bodies, which is exactly what CamerasCovered is for,
    so that's the primary source here — unlike an article, which is about one
    camera and reads Manufacturer/Model. Those two are the fallback for a row
    that names a single camera without filling the list in.
    """
    cams = [" ".join(x for x in (mk, md) if x).strip()
            for mk, md in parse_cameras_covered(row.get("CamerasCovered", ""))]
    cams = [c for c in cams if c]
    if cams:
        return cams
    one = publication_subject(row)
    return [one] if one else []


def publication_fields(row: dict) -> dict:
    """The publication half of a repo IA descriptor, for an issue of a journal.

    The site models a publication as a run of issues — site/_data/publications/
    <id>.json holds the run's title and description, and the issues join to it on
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

    A whole issue is titled for its date even when a Manufacturer/Model has been
    filled in: that's a note about what the issue covers, not what the document
    is. Two dated SPT rows carry both, and titling them for the camera would
    leave them indistinguishable from the standalone article on the same body.
    The camera isn't lost — build_description still names it.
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
    make = (row.get("Manufacturer") or "").strip()
    model = (row.get("Model") or "").strip()
    subject = " ".join(x for x in (make, model) if x).strip()
    if row_category(row) == "publications":
        pub = row_publication(row)
        issue = (row.get("IssueDate") or "").strip()
        # An article about a camera says so; a whole issue reads as an issue of
        # its series, plus whatever camera it's on record as covering.
        article_subject = publication_article_subject(row)
        if article_subject:
            base = PUBLICATION_PROSE.get(pub) or publication_display(pub) or "Publication"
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
    bits = [(row.get("Manufacturer") or "").strip(),
            (row.get("Model") or "").strip(),
            doctype_display(doc_key(row)) if row.get("DocType") else ""]
    return " ".join(b for b in bits if b).strip()


def doctype_display(slug: str) -> str:
    """Display name for a DocType or a combined document key."""
    for s, disp, _kw, _d in DOC_GUESS_TABLE + DOC_TYPES:
        if s == slug:
            return disp
    return slug or "Document"


def normalise_filename(name: str) -> str:
    """Force a filename to lowercase kebab-case, keeping the extension.

    Applied to every output filename, whether generated or typed into
    NewFilename. sanitize_component() preserves case, so auto_filename would
    otherwise inherit the Manufacturer/Model capitalisation and emit
    `Fuji-Fujica-ST605-service-manual.pdf`. The name reaches the Internet
    Archive as the file's name inside the item, where it can't be renamed, so
    it has to be right before the upload rather than tidied afterwards.
    """
    stem, ext = os.path.splitext((name or "").strip())
    return (norm(stem) or "document") + (ext.lower() or ".pdf")


def build_output_path(row: dict) -> str:
    """Destination relative to PROCESSED: <type>/<manufacturer>/<file>.

    Category (manuals/articles) is deliberately NOT a path level — the
    distinction doesn't matter for finding a file, and it made the tree depend on
    a value that's often unset, stranding documents under `_unclassified/`.

    Publications keep their own branch: they're grouped by journal rather than
    by camera make, which is the same <type>/<publisher>/<file> shape.
    """
    fname = normalise_filename((row.get("NewFilename") or "").strip()
                               or auto_filename(row))
    cat = row_category(row)
    if cat == "publications":
        pub = sanitize_component(row_publication(row) or "misc")
        return os.path.join("publications", pub, fname)
    if course_lessons.is_lesson(row):
        return os.path.join(*course_lessons.OUTPUT_DIR, fname)
    prod = sanitize_component(row.get("ProductType") or "film-cameras")
    make = sanitize_component(row.get("Manufacturer") or "_unknown")
    return os.path.join(prod, make, fname)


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
    slug = doc_key(row)
    if course_lessons.is_lesson(row):
        return course_lessons.filename_stem(row) + ".pdf"
    if slug in PUBLICATION_TITLE:
        _name, series, _prose = publication_series(row)
        series = sanitize_component(series or row_publication(row) or "publication")
        # Same split as the title, and without one or the other every
        # publication row lands on `publications/spt-journal/spt-journal.pdf`
        # and they overwrite each other — 25 of them did.
        #
        # An issue leads with a sortable numeric date, so a directory listing of
        # a run of the periodical is in publication order; the series name
        # follows, which is what keeps two series sharing this folder apart;
        # then the issue is named in words. The date appears twice on purpose,
        # doing two different jobs — `1975-09` sorts but can't say the issue ran
        # to October, `september-october-1975` says so but can't sort:
        #
        #     1975-09-spt-journal-september-october-1975.pdf
        if is_publication_issue(row):
            issue = row.get("IssueDate")
            stem = "-".join(x for x in (issue_date_iso(issue) or issue_slug(issue),
                                        series, issue_name_slug(issue)) if x)
        else:
            stem = "-".join(x for x in (sanitize_component(publication_article_subject(row)),
                                        series) if x)
        return (stem or series) + ".pdf"
    bits = [row.get("Manufacturer", ""), row.get("Model", ""), slug]
    stem = "-".join(sanitize_component(b) for b in bits if b and b.strip())
    return (stem or "document") + ".pdf"


# --------------------------------------------------------------------------- #
# Reactive derivation
# --------------------------------------------------------------------------- #

# Recomputed from the key columns on EVERY scan. Correct a Manufacturer by
# hand and these follow on the next run — so don't hand-edit them, edit the key
# column instead and let it propagate.
DERIVERS = [
    ("Title", build_title),
    ("Author", build_author),
    ("Description", build_description),
    ("Keywords", build_keywords),
    ("OutputPath", build_output_path),
]


def derive_row(row: dict, cols=None) -> list:
    """Recompute the derived columns from the key columns. Unconditional — the
    caller is responsible for only passing rows the script still owns (State
    "new", or a row explicitly ticked for `recompute`). `cols` restricts which
    derived columns are rebuilt; None means all of them. Returns the names of the
    columns that changed."""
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
    # The repair course's DocType was "lessons" before it was named for National
    # Camera like its guides and articles.
    if row.get("DocType") in course_lessons.LEGACY_DOCTYPES:
        row["DocType"] = "national-camera-lessons"
    # DocType used to carry the series too ("spt-article"); it's now DocType
    # "article" + Series "spt-journal". doc_key() reproduces the old slug, so
    # nothing derived from it changes.
    if row.get("DocType") in DOC_KEYS:
        row["DocType"], series = DOC_KEYS[row["DocType"]]
        row["Series"] = row.get("Series") or series
    # "cameras" became "film-cameras" when the product types were split up. The
    # OutputPath of a frozen row keeps the old folder: it's what was staged and
    # uploaded, and moving it would orphan the IA item's name.
    if row.get("ProductType") in LEGACY_PRODUCT_TYPES:
        row["ProductType"] = LEGACY_PRODUCT_TYPES[row["ProductType"]]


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

def cmd_scan(args):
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

    for path in incoming:
        prog.tick(_short(os.path.basename(path)))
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
            # Only still-"new" rows are ours to touch. Guesses fill BLANK key
            # cells only (unless --force-refresh): anything you typed stands, and
            # becomes the input the derived columns are computed from.
            if row.get("State") == "new":
                refreshed += apply_guesses(row, name, path,
                                           force=args.force_refresh)
            _maybe_fingerprint(row, path)  # refreshes new + version-stale entries
            continue

        row = {c: "" for c in COLUMNS}
        row.update(FileID=fid, RawPath=rel, State="new")
        apply_guesses(row, name, path, force=True)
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
        elif row.get("State") in ON_ARCHIVE_STATES:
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


def cmd_recompute(args):
    """Rebuild the derived columns on rows ticked Recompute — any State but the
    ON_ARCHIVE_STATES (uploaded, archived, processed).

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

    It re-guesses the key columns too, because a derived column is only as good
    as its inputs: an improved guesser is no use if IssueDate stays blank on the
    row that needed it. Blank cells only by default, exactly as scan does, so
    anything you typed survives. --force-refresh re-guesses even non-blank ones,
    which is how a corrected taxonomy reaches a frozen row — scoped to the rows
    you ticked, unlike `scan --force-refresh` which re-guesses every `new` row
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
    # else; re-guessing key columns under it would change columns not asked for.
    reguess = cols is None
    how = " (re-guessing key columns too)" if reguess and args.force_refresh else ""
    print(f"recompute: {len(todo)} row(s) ticked; rebuilding {what}{how}.")
    if reguess and args.force_refresh:
        # The guesser is weaker than a person: it reads DocType out of the
        # filename, so a hand-set spt-article on SPT-Canon-FTb-service.pdf goes
        # back to service-manual. Scope with --only and read the diff.
        print("           WARNING — this overwrites key columns you set by hand, "
              "DocType included.\n"
              "           Check the diff below, or re-run with --dry-run first.")
    print()

    tracked = [c for c, _ in DERIVERS] + (GUESSED_KEY_COLUMNS if reguess else [])
    changed_rows = 0
    changed_cols = {}
    for row in todo:
        before = {c: (row.get(c) or "").strip() for c in tracked}
        changed = []
        if reguess:
            name = os.path.basename(row.get("RawPath") or "")
            apply_guesses(row, name, row.get("RawPath") or "", args.force_refresh)
            changed += [c for c in GUESSED_KEY_COLUMNS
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


def apply_guesses(row: dict, name: str, path: str, force: bool) -> int:
    """Fill guessed key columns. If not force, only fill blanks. Returns 1 if changed."""
    slug, needs_date = guess_doc_key(name)
    doctype, series = split_doc_key(slug)
    make, model = guess_make_model(name, path)
    # Neither a publication nor a course lesson is filed by product type.
    lesson_key = slug == "national-camera-lessons"
    filed_by_type = slug not in PUBLICATION_TITLE and not lesson_key
    lesson, part = course_lessons.guess_lesson(name) if lesson_key else ("", "")
    guesses = {
        "DocType": doctype,
        "Series": series,
        "ProductType": guess_product_type(name) if filed_by_type else "",
        "Source": guess_source(slug),
        "Manufacturer": make,
        "Model": model,
        # Publications only: a month+year in any other filename is unlikely to
        # be an issue number. It's what separates one journal issue from the
        # next in the title and the output path, so a blank one collides.
        # A bare year counts only on a whole issue, where it's an annual index.
        "IssueDate": (guess_issue_date(name, year_only_ok=slug in PUBLICATION_ISSUE_TYPES)
                      if slug in PUBLICATION_TITLE else ""),
        # LessonTitle isn't in the filename; identify reads it off the page.
        "Lesson": lesson,
        "LessonPart": part,
    }
    changed = False
    for k, v in guesses.items():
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
#   Manufacturer        -> the output path, and the IA `manufacturer` field
#   ProductType         -> the top level of the output path
#   DocType             -> the IA `documenttype`, and drives Source and the category
# Model is NOT required: it's legitimately blank on documents covering several
# bodies, where the list lives in CamerasCovered instead. Author is not required
# either — build_author leaves it blank for articles by design.
REQUIRED_FOR_PROCESS = ["Title", "Description", "Manufacturer", "ProductType", "DocType"]

# A whole issue of a journal needs only those first two. Not a relaxation of the
# rule above so much as the same rule applied to a different kind of document:
# none of the other three has a value to be missing. An issue carries articles on
# a dozen bodies from as many makes, so there is no one Manufacturer — that's what
# CamerasCovered is for, and issue_covered() reads it for the description.
# ProductType is blank on every publication by design (guess_key_columns() sets it
# to "" for anything in PUBLICATION_TITLE), and neither column is a path level
# here: build_output_path() sends publications to publications/<journal>/ instead.
# DocType isn't listed because it can't be blank — it's what identified the row as
# an issue in the first place.
REQUIRED_FOR_PUBLICATION_ISSUE = ["Title", "Description"]


# A course lesson likewise: it's about a lesson, not a camera, so there is no
# Manufacturer to be missing, and build_output_path() files it under courses/
# rather than <producttype>/<make>/.
REQUIRED_FOR_COURSE_LESSON = ["Title", "Description"]


def required_for_process(row: dict) -> list:
    """The columns this particular row has to have filled before `process` runs."""
    if is_publication_issue(row):
        return REQUIRED_FOR_PUBLICATION_ISSUE
    if course_lessons.is_lesson(row):
        return REQUIRED_FOR_COURSE_LESSON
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

# The 413 rows with a PublishedPath already have a compressed copy in the repo —
# that's what `process` reads. Everything else is a raw scan, and has to be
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
    """Compress src to dst, keeping whichever is smaller: the compressed copy or
    the cleaned source. Returns the size staged at dst; raises on failure.

    pdfCompress can make a file bigger — an Acrobat Distiller PDF is often
    already compact — and there's no point uploading the larger copy. The
    fallback is the cleaned source (decrypted, empty form dropped), never the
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
        if original <= compressed:
            print(f"        compressing made it bigger ({original:,} -> {compressed:,} "
                  "bytes): keeping the original")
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
        "manufacturer": (row.get("Manufacturer") or "").strip(),
        "model": (row.get("Model") or "").strip(),
        "producttype": (row.get("ProductType") or "").strip(),
        # Human-readable, via the curated display names in DOC_TYPES rather than a
        # title-cased slug: that turns spt-article into "SPT Journal Article", not
        # "Spt Article", and ccm-article into "Camera Craftsman Article".
        "documenttype": doctype_display(doc_key(row)) if row.get("DocType") else "",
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

    Needed because OutputPath is derived from DocType/ProductType/Manufacturer,
    but derivation only reaches rows in `new` — so a correction to a `ready` row
    leaves its path pointing at the old classification (files stranded under
    `_unclassified/`, or under `lenses/` when they're cameras).

    Updating the cell alone isn't enough: the staged PDF would stay where nothing
    looks for it again, and the check stage's size check silently skips rows whose
    local file is missing, so the drift would never be reported.

    The file is located by BASENAME across the whole tree rather than assumed to
    sit at the old OutputPath, so a file already moved by hand is still found.
    Rows with an ArchiveId are skipped: their OutputPath is the record of the
    name the file was uploaded under, and for a never-published row it is also
    what the site descriptor is keyed by — changing it (a slug rule changing is
    enough) would point the site at a stem that doesn't match the item.

    Returns (paths_changed, files_moved, failures).
    """
    staged = index_staged_files()
    ambiguous = {k: v for k, v in staged.items() if len(v) > 1}
    if ambiguous:
        print(f"      warning: {len(ambiguous)} basename(s) appear more than once "
              "under processed-files/; leaving those alone:")
        for k, v in list(ambiguous.items())[:5]:
            print(f"        {k} -> {v}")

    changed = moved = failed = 0
    for row in rows:
        if row.get("State") in DERIVED_STATES:
            continue                    # scan's derivation already owns these
        if (row.get("ArchiveId") or "").strip():
            continue                    # on IA: OutputPath records the upload
        new = build_output_path(row)
        if (row.get("OutputPath") or "").strip() != new:
            if not dry_run:
                row["OutputPath"] = new
            changed += 1

        where = staged.get(os.path.basename(new).lower())
        if not where or len(where) > 1 or where[0] == new:
            continue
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


def cmd_rebuild_taxonomy(args):
    n = rebuild_taxonomy(args.site)
    global _TAXONOMY
    _TAXONOMY = None  # force reload on next guess
    print(f"rebuild-taxonomy: wrote {n} make/model pairs -> {TAXONOMY_PATH}")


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
                        help="run 1: register new files, guess key columns, derive the rest")
    ps.add_argument("--force-refresh", action="store_true",
                    help="re-guess key columns on still-'new' rows (overwrites guesses)")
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
    ps.set_defaults(func=cmd_scan)

    prc = sub.add_parser("recompute",
                         help="rebuild the derived columns on rows ticked "
                              "Recompute, whatever their State")
    prc.add_argument("--cols",
                     help="comma-separated derived columns to rebuild "
                          f"(default: all — {', '.join(c for c, _ in DERIVERS)})")
    prc.add_argument("--only", help="substring filter on RawPath / Title")
    prc.add_argument("--force-refresh", action="store_true",
                     help="re-guess the key columns even where they're already "
                          "filled in, not just blanks (ticked rows only)")
    prc.add_argument("--dry-run", action="store_true",
                     help="show what would change; leaves the ticks in place")
    prc.add_argument("--verbose", action="store_true",
                     help="also list ticked rows that came out unchanged")
    prc.set_defaults(func=cmd_recompute)

    pp = sub.add_parser("process",
                        help="move every row as far as it can go: scan, upload ready "
                             "rows, check uploaded ones for IA's thumbnail, link "
                             "archived ones on the site")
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
    pp.add_argument("--force-upload", action="store_true",
                    help="re-upload rows that are already on the Internet Archive "
                         "(use with --only)")
    pp.add_argument("--adopt", action="store_true",
                    help="before uploading, check whether ready rows are already on "
                         "IA and record their ArchiveId if so (recovers uploads that "
                         "never got written to the library)")
    pp.add_argument("--rederive", action="store_true",
                    help="re-submit IA's derive for uploaded items still without a "
                         "thumbnail and with nothing queued")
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

    pt = sub.add_parser("rebuild-taxonomy",
                        help="regenerate taxonomy.json from the repaircameras.org site")
    pt.add_argument("--site", required=True,
                    help="path to the repaircameras.org checkout (or its site/cameras dir)")
    pt.set_defaults(func=cmd_rebuild_taxonomy)

    args = p.parse_args(argv)
    # Commands that can refuse to act return non-zero so a shell `&&` chain
    # stops. The rest return None, which is a clean exit.
    sys.exit(args.func(args) or 0)


if __name__ == "__main__":
    main()
