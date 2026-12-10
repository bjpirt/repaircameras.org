"""build_author: who the Author column says wrote a document."""

import pytest

import process_library as pl
from conftest import make_row


def author(**kw):
    return pl.build_author(make_row("x", "x.pdf", "guessed", **kw))


def test_manual_is_by_its_manufacturer():
    assert author(DocType="service-manual", Manufacturer="Nikon", Model="X") == "Nikon"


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


def test_title_override_never_changes_the_filename():
    kw = dict(DocType="service-manual", Manufacturer="Nikon",  Model="F3", ProductType="film-cameras")
    plain = make_row("x", "x.pdf", "guessed", **kw)
    overridden = make_row("x", "x.pdf", "guessed", TitleOverride="Something Else", **kw)
    assert pl.build_output_path(plain) == pl.build_output_path(overridden)


def test_title_override_beats_a_course_lesson_title():
    row = make_row("x", "x.pdf", "guessed", DocType="lesson", Lesson="13",
                   LessonPart="Text", TitleOverride="My Title")
    assert pl.build_title(row) == "My Title"
