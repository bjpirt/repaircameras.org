"""The National Camera repair course: guessing, derivation, the legacy slug, and the
lesson columns through scan, identify and the app."""

import json
import urllib.request

import pytest

import course_lessons
import identify
import process_library as pl
from conftest import make_row, read_library, write_text_pdf

LESSON = course_lessons.DOCTYPE


def lesson_row(**fields):
    row = make_row("les000000001", "s3/repair-course-Lesson-13-Study-Procedures.pdf", "new",
                   DocType=LESSON, **fields)
    pl.derive_row(row)
    return row


# --------------------------------------------------------------------------- #
# guess_lesson — every filename shape the library actually has
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("name,expected", [
    ("repair-course-Lesson-1-Study-Procedures.pdf", ("1", "Study Procedures")),
    ("repair-course-Lesson-1-text.pdf", ("1", "Text")),
    ("repair-course-Lesson-2-vocab.pdf", ("2", "Vocabulary")),
    ("repair-course-Lesson-12-assignment.pdf", ("12", "Assignment")),
    ("repair-course-Lesson-16-17-Study-Procedures.pdf", ("16-17", "Study Procedures")),
    ("repair-course-Lesson-16-17-text.pdf", ("16-17", "Text")),
    ("repair-course-Lesson-6-supplement.pdf", ("6", "Supplement")),
    ("repair-course-Lesson-6-instamatic100-supplement.pdf", ("6", "Instamatic100 Supplement")),
    ("repair-course-Lesson-7-cycles-of-operation.pdf", ("7", "Cycles of Operation")),
    ("repair-course-Lesson-7-pronto-cycle-ops.pdf", ("7", "Pronto Cycle Ops")),
    ("Repair-Course-Lesson-8-Prontor-511LK.pdf", ("8", "Prontor 511LK")),
    ("repair-course-Lesson-15-ProntorSVS.pdf", ("15", "ProntorSVS")),
    ("NatCam-ReplicateParts.pdf", ("", "")),
])
def test_guess_lesson(name, expected):
    assert course_lessons.guess_lesson(name) == expected


def test_lesson_doctype_outranks_service_and_repair():
    assert pl.guess_doctype("repair-course-Lesson-9-compur-servicesheet.pdf")[0] == LESSON
    assert pl.guess_doctype("repair-course-Lesson-4-text.pdf")[0] == LESSON


# --------------------------------------------------------------------------- #
# Derivation
# --------------------------------------------------------------------------- #

def test_full_lesson():
    row = lesson_row(Lesson="13", LessonPart="Study Procedures",
                     LessonTitle="35mm Disassembly Technique")
    assert row["Title"] == ("National Camera Lesson 13: 35mm Disassembly Technique "
                            "(Study Procedures)")
    assert row["Description"] == ('Study Procedures for lesson 13 of the National Camera '
                                  'repair course, "35mm Disassembly Technique"')
    assert row["OutputPath"] == ("courses/national-camera/"
                                 "national-camera-lesson-13-study-procedures.pdf")
    assert row["Author"] == "National Camera"
    assert "repair course" in row["Keywords"]


def test_single_digit_lesson_is_padded_so_it_sorts():
    row = lesson_row(Lesson="1", LessonPart="Text")
    assert row["Title"] == "National Camera Lesson 1 (Text)"
    assert row["OutputPath"].endswith("/national-camera-lesson-01-text.pdf")
    double = lesson_row(Lesson="16-17", LessonPart="Text")
    assert double["OutputPath"].endswith("/national-camera-lesson-16-17-text.pdf")


def test_lesson_without_part():
    row = lesson_row(Lesson="4", LessonTitle="Photographic Techniques")
    assert row["Title"] == "National Camera Lesson 4: Photographic Techniques"
    assert row["Description"] == ('Lesson 4 of the National Camera repair course, '
                                  '"Photographic Techniques"')


def test_unnumbered_course_booklet():
    row = lesson_row(LessonTitle="Testing Shutter Speeds")
    assert row["Title"] == "National Camera Course: Testing Shutter Speeds"
    assert row["OutputPath"] == ("courses/national-camera/"
                                 "national-camera-course-testing-shutter-speeds.pdf")


def test_supplement_names_its_camera():
    row = lesson_row(Lesson="6", LessonPart="Instamatic 100 Supplement",
                     Manufacturer="Kodak", Model="Instamatic 100")
    assert row["Description"].endswith(", covering the Kodak Instamatic 100")
    assert row["OutputPath"].startswith("courses/national-camera/")   # not cameras/Kodak/


def test_parts_of_one_lesson_no_longer_collide():
    paths = {lesson_row(Lesson="13", LessonPart=p)["OutputPath"]
             for p in ("Text", "Study Procedures", "Assignment")}
    assert len(paths) == 3


def test_new_filename_still_wins():
    row = lesson_row(Lesson="13", LessonPart="Text", NewFilename="my-name.pdf")
    assert row["OutputPath"] == "courses/national-camera/my-name.pdf"


def test_product_type_left_out_of_keywords():
    row = lesson_row(Lesson="13", ProductType="film-cameras")
    assert "cameras" not in row["Keywords"].split(", ")


def test_process_needs_no_manufacturer_for_a_lesson():
    row = lesson_row(Lesson="13", LessonPart="Text")
    assert pl.required_for_process(row) == ["Title", "Description"]
    assert [c for c in pl.required_for_process(row) if not row.get(c)] == []


# --------------------------------------------------------------------------- #
# The old slug, scan, identify
# --------------------------------------------------------------------------- #

def test_legacy_lessons_slug_mapped_on_load(library):
    s = pl.LibraryStore(pl.LIBRARY_PATH, pl.COLUMNS)
    rows = s.load()
    rows[0]["DocType"] = "lessons"
    s.save(rows)
    pl._STORE = None
    r = next(r for r in pl.load_library() if r["FileID"] == rows[0]["FileID"])
    assert r["DocType"] == LESSON


def test_scan_guesses_lesson_columns(raw_pdfs, isolate_paths):
    path = isolate_paths["INCOMING"] / "s3" / "repair-course-Lesson-16-17-Study-Procedures.pdf"
    write_text_pdf(str(path), ["lesson page"])
    with pytest.raises(SystemExit) as e:
        pl.main(["scan", "--no-fingerprint"])
    assert e.value.code == 0
    row = next(r for r in read_library().values()
               if r["RawPath"].endswith("Lesson-16-17-Study-Procedures.pdf"))
    assert (row["DocType"], row["Lesson"], row["LessonPart"], row["ProductType"]) == (
        LESSON, "16-17", "Study Procedures", "")
    assert row["OutputPath"] == ("courses/national-camera/"
                                 "national-camera-lesson-16-17-study-procedures.pdf")


def test_identify_sets_lesson_title():
    row = lesson_row(Lesson="13", LessonPart="Text")
    identify.apply_answer(row, {"LessonTitle": "35mm Disassembly Technique"})
    assert row["State"] == "guessed"
    assert row["Title"] == "National Camera Lesson 13: 35mm Disassembly Technique (Text)"


def test_brief_explains_lesson_columns():
    brief = identify.build_brief([])
    assert "LessonTitle" in brief and LESSON in brief


# --------------------------------------------------------------------------- #
# The app
# --------------------------------------------------------------------------- #

def test_app_saves_lesson_fields(app_server):
    base = app_server[0]
    body = json.dumps({"fields": {"DocType": LESSON, "Lesson": "5", "LessonPart": "Text",
                                  "LessonTitle": "Leaf Shutters"},
                       "action": "save"}).encode()
    req = urllib.request.Request(base + "/api/row/aaa000000003", data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        assert r.status == 200
    row = read_library()["aaa000000003"]
    assert row["Title"] == "National Camera Lesson 5: Leaf Shutters (Text)"
    assert row["OutputPath"].startswith("courses/national-camera/")


@pytest.mark.e2e
def test_edit_page_shows_lesson_fields(page, app_server):
    from playwright.sync_api import expect
    base = app_server[0]
    page.goto(f"{base}/edit/aaa000000003")
    expect(page.locator("body[data-ready='1']")).to_have_count(1)
    page.select_option("#f-DocType", LESSON)
    page.fill("#f-Lesson", "5")
    page.fill("#f-LessonTitle", "Leaf Shutters")
    expect(page.locator("#preview dd[data-col='Title']")).to_have_text(
        "National Camera Lesson 5: Leaf Shutters")
