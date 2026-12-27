"""build_author: who the Author column says wrote a document."""

import pytest

import process_library as pl
from conftest import make_row


def author(**kw):
    return pl.build_author(make_row("x", "x.pdf", "guessed", **kw))


def test_manual_is_by_its_manufacturer():
    assert author(DocType="service-manual", Manufacturer="Nikon", Model="X") == "Nikon"


def test_a_third_party_manual_has_no_author_without_override():
    assert author(DocType="service-manual", Manufacturer="Nikon", Model="X",
                  Source="third-party") == ""
    assert author(DocType="service-manual", Manufacturer="Nikon", Model="X",
                  Source="third-party", AuthorOverride="Ed Romney") == "Ed Romney"


def test_guide_is_blank_without_override():
    assert author(DocType="repair-guide", Manufacturer="Minolta", Model="X") == ""


@pytest.mark.parametrize("doctype, series", [("guide", "national-camera"),
                                             ("article", "national-camera"),
                                             ("lesson", "national-camera"),
                                             ("lesson", "")])
def test_national_camera_wrote_its_own(doctype, series):
    assert author(DocType=doctype, Series=series, Manufacturer="Norita", Model="X") == "National Camera"


def test_override_wins_over_everything():
    assert author(DocType="service-manual", Manufacturer="Nikon", Model="X",
                  AuthorOverride=" Mel Parker Jones ") == "Mel Parker Jones"
    assert author(DocType="lesson", AuthorOverride="Someone") == "Someone"


# --- Title / Description overrides: the same say-so as AuthorOverride --------- #

def test_title_and_description_overrides_win():
    row = make_row("x", "x.pdf", "guessed", DocType="service-manual", Manufacturer="Nikon",
                   Model="F3", TitleOverride=" Nikon F3 Service Manual (Russian) ",
                   DescriptionOverride="Russian translation of the Nikon F3 service manual")
    assert pl.build_title(row) == "Nikon F3 Service Manual (Russian)"
    assert pl.build_description(row) == "Russian translation of the Nikon F3 service manual"


def test_blank_overrides_generate_as_before():
    row = make_row("x", "x.pdf", "guessed", DocType="service-manual", Manufacturer="Nikon",
                   Model="F3", TitleOverride="  ", DescriptionOverride="")
    assert pl.build_title(row) == "Nikon F3 Service Manual"
    assert pl.build_description(row) == "Service Manual for the Nikon F3"


def test_the_filename_follows_the_title():
    kw = dict(DocType="service-manual", Manufacturer="Nikon", Model="F3")
    plain = make_row("x", "x.pdf", "guessed", **kw)
    assert pl.build_output_path(plain) == "film-cameras/Nikon/nikon-f3-service-manual.pdf"
    overridden = make_row("x", "x.pdf", "guessed", TitleOverride="Nikon F3 Manual (Russian)", **kw)
    assert pl.build_output_path(overridden) == "film-cameras/Nikon/nikon-f3-manual-russian.pdf"
    named = make_row("x", "x.pdf", "guessed", TitleOverride="Nikon F3 Manual (Russian)",
                     NewFilename="nikon-f3-ru", **kw)
    assert pl.build_output_path(named) == "film-cameras/Nikon/nikon-f3-ru.pdf"


def test_an_article_is_named_after_its_title():
    row = make_row("x", "x.pdf", "guessed", DocType="article", Series="spt-journal",
                   Manufacturer="Nikon", Model="FE")
    assert pl.auto_filename(row) == pl.sanitize_component(pl.build_title(row)) + ".pdf"


def test_issues_and_lessons_keep_names_that_sort():
    issue = make_row("x", "x.pdf", "guessed", DocType="issue", Series="spt-journal",
                     IssueDate="1980-1112")
    assert pl.auto_filename(issue) == "1980-11-spt-journal-november-december-1980.pdf"
    lesson = make_row("x", "x.pdf", "guessed", DocType="lesson", Series="national-camera",
                      Lesson="2", LessonPart="Assignment", LessonTitle="The Camera")
    assert pl.auto_filename(lesson).startswith("national-camera-lesson-02")


def test_title_override_beats_a_course_lesson_title():
    row = make_row("x", "x.pdf", "guessed", DocType="lesson", Lesson="13",
                   LessonPart="Text", TitleOverride="My Title")
    assert pl.build_title(row) == "My Title"


# --- A model that names its make ------------------------------------------ #

def test_a_model_wearing_its_makes_alias_isnt_led_by_the_make():
    """Fujica is an alias of the Fuji make: "Fujica ST801", not "Fuji Fujica ST801"."""
    row = make_row("x", "x.pdf", "guessed", DocType="repair-manual", Manufacturer="Fuji",
                   Model="Fujica ST801")
    assert pl.build_title(row) == "Fujica ST801 Repair Manual"


def test_a_description_leaves_out_a_make_the_model_names():
    """The description reads "Repair Manual for the Fujica ST801", as the title does."""
    row = make_row("x", "x.pdf", "guessed", DocType="repair-manual", Manufacturer="Fuji",
                   Model="Fujica ST801")
    assert "Fuji Fujica" not in pl.build_description(row)
    assert "Fujica ST801" in pl.build_description(row)


@pytest.mark.parametrize("make, model, expected", [
    ("Fuji", "Fujica ST801", True),
    ("Nikon", "Nikon", False),            # the model alone: keep the make
    ("Nikon", "F3", False),
    ("Canon", "Canonet QL17", False),     # a word that only starts like the make
    ("", "Fujica ST801", False),
])
def test_model_names_make(make, model, expected):
    assert pl.model_names_make(make, model) is expected
