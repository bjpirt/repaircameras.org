"""DocType guessing and the text derived from it, for types without a module of their own."""

import pytest

import process_library as pl
from conftest import make_row


@pytest.mark.parametrize("name, expected", [
    ("contax-iia-service-notes.pdf", "service-notes"),
    ("Leica-M3-tech-notes.pdf", "service-notes"),
    ("Canon-AE1-TechNotes.pdf", "service-notes"),
    # Not ours: another publisher's ServiceNotes series stays where it was.
    ("Kodak-Supermatic-Shutter-USN-ServiceNotes1950.pdf", "service-manual"),
    ("SPT-ServiceNotes-NovDec1971.pdf", "spt-service-notes"),
    ("nikon-f3-service-manual.pdf", "service-manual"),
])
def test_guess_doctype_service_notes(name, expected):
    assert pl.guess_doc_key(name)[0] == expected


def test_service_notes_text():
    row = make_row("aaa111111111", "misc/contax.pdf", ProductType="film-cameras", DocType="service-notes",
                   Manufacturer="Contax", Model="IIa", AuthorOverride="Rick Oleson")
    pl.derive_row(row)
    assert row["Title"] == "Contax IIa Service Notes"
    assert row["Description"] == "Service Notes for the Contax IIa"
    assert row["Author"] == "Rick Oleson"
    assert pl.row_category(row) == "articles"
    assert row["OutputPath"] == "film-cameras/Contax/contax-iia-service-notes.pdf"


def test_service_notes_have_no_default_author():
    row = make_row("aaa111111111", "misc/contax.pdf", ProductType="film-cameras", DocType="service-notes",
                   Manufacturer="Contax", Model="IIa")
    pl.derive_row(row)
    assert row["Author"] == ""


# -- ProductType ------------------------------------------------------------------

@pytest.mark.parametrize("name,expected", [
    ("Nikon SB-600 RM PL - parts list.pdf", "flashes"),
    ("Canon Speedlite 420EX SM PL - parts list.pdf", "flashes"),
    ("Minolta Flashmeter IV.pdf", "meters"),                 # meter before flash
    ("Sekonic-L758DR-Parts.pdf", "meters"),
    ("Kodak-Flash-Supermatic-Shutter-Service.pdf", "shutters"),  # shutter before flash
    ("Copal-1-Parts.pdf", "shutters"),
    ("Nikon Motordrive MD12 - repair manual.pdf", "camera-accessories"),
    ("Durst Enlarger 900 - service manual.pdf", "darkroom"),
    ("Epson-SP1200-Service.pdf", "scanners-printers"),
    ("Olympus-Stylus-Epic-Parts.pdf", "film-cameras"),        # the camera, not a printer
    ("Bolex H16 - repair manual.pdf", "cine-cameras"),
    ("Sears Projector 9288-89 - service manual.pdf", "projectors"),
    ("NatCam-Auto-Collimators.pdf", "tools"),
    ("Minolta SRT metering system - reference table.pdf", "film-cameras"),
    ("Canon EF 50mm f1.8 - parts list.pdf", "lenses"),
    ("Nikon F3 - repair manual.pdf", "film-cameras"),
])
def test_guess_product_type(name, expected):
    assert pl.guess_product_type(name) == expected
    assert expected in pl.PRODUCT_TYPES


def test_old_cameras_value_is_mapped_on_read_but_not_accessories():
    row = make_row("aaa111111111", "a.pdf", "processed", ProductType="cameras",
                   OutputPath="cameras/Nikon/nikon-f3-repair-manual.pdf")
    pl.normalise_legacy_values(row)
    assert row["ProductType"] == "film-cameras"
    assert row["OutputPath"] == "cameras/Nikon/nikon-f3-repair-manual.pdf"   # frozen
    row = make_row("aaa111111112", "b.pdf", "new", ProductType="accessories")
    pl.normalise_legacy_values(row)
    assert row["ProductType"] == "accessories"          # split six ways: reclassified


# -- DocType + Series ----------------------------------------------------------------

@pytest.mark.parametrize("old, doctype, series", [
    ("spt-article", "article", "spt-journal"),
    ("spt-journal", "issue", "spt-journal"),
    ("spt-service-notes", "issue", "spt-service-notes"),
    ("ccm-article", "article", "camera-craftsman"),
    ("ccm-issue", "issue", "camera-craftsman"),
    ("national-camera-lessons", "lesson", "national-camera"),
    ("lessons", "lesson", "national-camera"),
    ("national-camera-guide", "guide", "national-camera"),
    ("national-camera-article", "article", "national-camera"),
])
def test_old_combined_doctypes_split_on_read_and_derive_the_same(old, doctype, series):
    fields = dict(Manufacturer="Nikon", Model="FG", IssueDate="1976-0506", Lesson="13")
    before = make_row("aaa111111111", "a.pdf", "guessed", DocType=old, **fields)
    after = dict(before)
    pl.normalise_legacy_values(after)
    assert (after["DocType"], after["Series"]) == (doctype, series)
    key = "national-camera-lessons" if old == "lessons" else old
    assert pl.doc_key(after) == key
    pl.derive_row(after)
    if old != "lessons":                 # "lessons" itself derives nothing special
        pl.derive_row(before)
        for col, _ in pl.DERIVERS:
            assert after[col] == before[col], col


def test_guess_splits_series_from_doctype():
    assert pl.guess_doctype("SPT-ServiceNotes-NovDec1971.pdf") == ("issue", "spt-service-notes", True)
    assert pl.guess_doctype("repair-course-Lesson-4-text.pdf")[:2] == ("lesson", "national-camera")
    assert pl.guess_doctype("nikon-f3-service-manual.pdf") == ("service-manual", "", False)


@pytest.mark.parametrize("name, expected", [
    ("Nikon F2 design changes - service bulletin.pdf", "service-bulletin"),
    ("Olympus IS3-3000 - adjustment guide.pdf", "adjustment-guide"),
    ("Yashica Mat 124 Installation Guide 2020.pdf", "installation-guide"),
])
def test_new_document_kinds(name, expected):
    assert pl.guess_doctype(name)[0] == expected
    assert expected in [slug for slug, *_ in pl.DOC_TYPES]


def test_ia_metadata_names_the_series():
    row = make_row("aaa111111111", "a.pdf", "ready", DocType="article", Series="spt-journal",
                   Manufacturer="Nikon", Model="FG")
    pl.derive_row(row)
    meta = pl.build_ia_metadata(row)
    assert meta["series"] == "SPT Journal"
    assert meta["documenttype"] == "SPT Journal Article"
    assert row["Title"] == "Nikon FG SPT Article"
