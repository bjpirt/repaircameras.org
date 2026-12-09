"""
The National Camera repair course: how a lesson file is recognised, guessed and
named.

The course came as ~45 separate PDFs — each lesson split into its text, study
procedures, assignment, vocabulary and supplements (`repair-course-Lesson-13-
Study-Procedures.pdf`). None of them is about one camera, so the make/model shape
every other document derives from gives them all the same Title (`Lesson`) and
the same OutputPath (`cameras/unknown/lessons.pdf`). What tells them apart is
which lesson, which part of it, and what the lesson is about — three key columns
of their own (`Lesson`, `LessonPart`, `LessonTitle`), read here.

Kept out of process_library.py, which imports it; nothing here imports back, so
these are plain functions over strings and row dicts.
"""

import os
import re

DOCTYPE = "lesson"
SERIES = "national-camera"
# What the DocType was called before: "lessons", then "national-camera-lessons"
# (now DocType "lesson" + Series "national-camera"). normalise_legacy_values()
# maps both on read, so frozen rows move too.
LEGACY_DOCTYPES = {"lessons"}
# A branch of its own beside publications/, because a lesson has no make to file
# it under — and a make is what <producttype>/<make>/ needs.
OUTPUT_DIR = ("courses", "national-camera")
COURSE_NAME = "National Camera"
COLUMNS = ["Lesson", "LessonPart", "LessonTitle"]

# "Lesson-13-…", "Lesson-16-17-…" (one file for a double lesson). The number must
# end at a separator so "Lesson-8-Prontor-511LK" reads as lesson 8, part
# "Prontor 511LK", not lesson 8-511.
_LESSON_RE = re.compile(r"lesson[-_ ]*(\d+(?:-\d+)?)(?=[-_ ]|$)[-_ ]*(.*)$", re.I)
# The part names the course itself uses, spelled out where the filename shortened
# them. Anything else is title-cased from the filename for a reviewer to refine.
_PARTS = {
    "text": "Text",
    "vocab": "Vocabulary",
    "vocabulary": "Vocabulary",
    "assignment": "Assignment",
    "study-procedures": "Study Procedures",
    "studyprocedures": "Study Procedures",
    "supplement": "Supplement",
}
_SMALL_WORDS = {"of", "the", "and", "for", "in", "on", "to", "a"}


def is_lesson(row: dict) -> bool:
    return (row.get("DocType") or "").strip() in (DOCTYPE, "national-camera-lessons")


def _words(s: str) -> str:
    """'cycles-of-operation' -> 'Cycles of Operation'. Only the first letter of
    each word is raised, so '511LK' and 'Instamatic100' keep their case."""
    words = [w for w in re.split(r"[-_ ]+", s) if w]
    return " ".join(w if i and w.lower() in _SMALL_WORDS else w[:1].upper() + w[1:]
                    for i, w in enumerate(words))


def guess_lesson(name: str):
    """'repair-course-Lesson-16-17-Study-Procedures.pdf' -> ('16-17', 'Study Procedures').
    ('', '') when the filename names no lesson number."""
    stem = os.path.splitext(os.path.basename(name or ""))[0]
    m = _LESSON_RE.search(stem)
    if not m:
        return "", ""
    rest = m.group(2).strip("-_ ")
    part = _PARTS.get(rest.lower().replace("_", "-"), _words(rest)) if rest else ""
    return m.group(1), part


def _fields(row: dict):
    return tuple((row.get(c) or "").strip() for c in COLUMNS)


def padded(lesson: str) -> str:
    """'1' -> '01', '16-17' -> '16-17': two digits, so a listing sorts in course
    order (lesson-02 before lesson-10)."""
    return "-".join(p.zfill(2) if p.isdigit() else p for p in lesson.split("-"))


def build_title(row: dict) -> str:
    """'National Camera Lesson 13: 35mm Disassembly Technique (Study Procedures)'.
    A course booklet with no lesson number is 'National Camera Course: <title>'."""
    lesson, part, subject = _fields(row)
    head = f"{COURSE_NAME} Lesson {lesson}" if lesson else f"{COURSE_NAME} Course"
    if subject:
        head += f": {subject}"
    if part:
        head += f" ({part})"
    return head


def build_description(row: dict, covered: str = "") -> str:
    """One sentence saying which part of which lesson this is, what the lesson is
    about, and — for a supplement on one camera — which camera (`covered`,
    already joined: "Kodak Instamatic 100")."""
    lesson, part, subject = _fields(row)
    if lesson:
        out = f"Lesson {lesson} of the {COURSE_NAME} repair course"
        if part:
            out = f"{part} for lesson {lesson} of the {COURSE_NAME} repair course"
        if subject:
            out += f', "{subject}"'
    else:
        out = f"{COURSE_NAME} repair course material"
        if subject:
            out += f': "{subject}"'
        if part:
            out += f" ({part})"
    if covered:
        out += f", covering the {covered}"
    return out


def filename_stem(row: dict) -> str:
    """'national-camera-lesson-13-study-procedures'. The course is named in the
    stem, not only in the folder, because the stem is also the Internet Archive
    identifier, where a bare 'lesson-13-…' would say nothing. Not yet slugged:
    normalise_filename() does that for every output name."""
    lesson, part, subject = _fields(row)
    if lesson:
        bits = ["national-camera-lesson", padded(lesson), part]
    else:
        bits = ["national-camera-course", subject, part]
    return "-".join(b for b in bits if b)


def keywords(row: dict) -> list:
    return [COURSE_NAME, "repair course", "lesson"]

