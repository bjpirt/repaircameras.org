"""DocType identifying and the text derived from it, for types without a module of their own."""

import pytest

import process_library as pl
from conftest import make_row


@pytest.mark.parametrize("name, expected", [
    ("contax-iia-service-notes.pdf", "service-notes"),
    ("Leica-M3-tech-notes.pdf", "service-notes"),
    ("Canon-AE1-TechNotes.pdf", "service-notes"),
    # Not ours: another publisher's ServiceNotes series stays where it was.
    ("Kodak-Supermatic-Shutter-USN-ServiceNotes1950.pdf", "service-manual"),
    ("SPT-ServiceNotes-NovDec1971.pdf", "spt-service-notes-issue"),
    ("nikon-f3-service-manual.pdf", "service-manual"),
])
def test_identify_doctype_service_notes(name, expected):
    assert pl.identify_doc_key(name)[0] == expected


def test_service_notes_text():
    row = make_row("aaa111111111", "misc/contax.pdf", ProductType="film-cameras", DocType="service-notes",
                   Manufacturer="Contax", Model="IIa", AuthorOverride="Jo Repairer")
    pl.derive_row(row)
    assert row["Title"] == "Contax IIa Service Notes"
    assert row["Description"] == "Service Notes for the Contax IIa"
    assert row["Author"] == "Jo Repairer"
    assert pl.row_category(row) == "articles"
    assert row["OutputPath"] == "film-cameras/Contax/contax-iia-service-notes.pdf"


@pytest.mark.parametrize("doctype, author, title, description, filename", [
    # Rick Oleson's style isn't named: the site shows him as the author.
    ("service-notes", "Rick Oleson", "Contax IIa Service Note",
     "Service Note for the Contax IIa", "contax-iia-service-note.pdf"),
    ("installation-guide", "Rick Oleson", "Contax IIa Focusing Screen Installation Guide",
     "Focusing Screen Installation Guide for the Contax IIa",
     "contax-iia-focusing-screen-installation-guide.pdf"),
    ("installation-guide", "ProSeal", "ProSeal Contax IIa Light Seal Installation Guide",
     "ProSeal Light Seal Installation Guide for the Contax IIa",
     "proseal-contax-iia-light-seal-installation-guide.pdf"),
    # Only the author's own doc types, and only the author spelled exactly so.
    ("repair-guide", "Rick Oleson", "Contax IIa Repair Guide", "Repair Guide for the Contax IIa",
     "contax-iia-repair-guide.pdf"),
    ("service-notes", "R. Oleson", "Contax IIa Service Notes", "Service Notes for the Contax IIa",
     "contax-iia-service-notes.pdf"),
])
def test_some_authors_title_their_documents_their_way(doctype, author, title, description, filename):
    row = make_row("aaa111111111", "misc/contax.pdf", ProductType="film-cameras", DocType=doctype,
                   Manufacturer="Contax", Model="IIa", AuthorOverride=author)
    pl.derive_row(row)
    assert (row["Title"], row["Description"], row["Author"]) == (title, description, author)
    assert row["OutputPath"] == f"film-cameras/Contax/{filename}"


def test_a_title_override_beats_an_authors_title():
    row = make_row("aaa111111111", "oleson-tech-notes/000 - General Notes/Bokeh/What is Bokeh.pdf",
                   DocType="article", AuthorOverride="Rick Oleson",
                   TitleOverride="Rick Oleson - What's Bokeh Anyway?")
    pl.derive_row(row)
    assert row["Title"] == "Rick Oleson - What's Bokeh Anyway?"


@pytest.mark.parametrize("path, doc_key, author", [
    ("oleson-tech-notes/Mamiya/Medium Format/Mamiya C330.pdf", "service-notes", "Rick Oleson"),
    ("raw-files/oleson-tech-notes/Nikon/SLR/Lenses/50-2,0 Nikkor Non-AI Early.pdf",
     "service-notes", "Rick Oleson"),
    ("oleson-tech-notes/000 - Rick Oleson BrightScreen Focusing Screen Installation Instructions/"
     "Hasselblad 500CM Installation Guide 2024.pdf", "installation-guide", "Rick Oleson"),
    ("swiss-files/Canon/ProSeal Canonet (Early) precut kit #2.pdf", "installation-guide", "ProSeal"),
    ("oleson-tech-notes/000 - Jon Goodman ProSeal installation instructions/Nikon FM.pdf",
     "installation-guide", "ProSeal"),
    # Elsewhere, the filename alone decides, as before.
    ("swiss-files/Nikon/nikon-f3-service-manual.pdf", "service-manual", ""),
])
def test_identify_from_the_folder_and_name_the_author(path, doc_key, author):
    name = path.rsplit("/", 1)[1]
    assert pl.identify_doc_key(name, path)[0] == doc_key
    assert pl.identify_author(name, path) == author


def test_identifying_a_new_row_fills_in_the_author():
    row = {c: "" for c in pl.COLUMNS}
    path = "oleson-tech-notes/Mamiya/Medium Format/Mamiya C330.pdf"
    pl.apply_identification(row, "Mamiya C330.pdf", path, force=True)
    assert (row["DocType"], row["AuthorOverride"]) == ("service-notes", "Rick Oleson")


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
def test_identify_product_type(name, expected):
    assert pl.identify_product_type(name) == expected
    assert expected in pl.PRODUCT_TYPES


# -- DocType + Series ----------------------------------------------------------------

@pytest.mark.parametrize("doctype, series, key", [
    ("article", "spt-journal", "spt-journal-article"),
    ("issue", "spt-service-notes", "spt-service-notes-issue"),
    ("guide", "national-camera", "national-camera-guide"),
    # The course is the only one there is, so a lesson is in it whatever Series says.
    ("lesson", "", "national-camera-lesson"),
    # A pair the series doesn't list is a document with no series.
    ("guide", "spt-journal", "guide"),
    ("service-manual", "", "service-manual"),
])
def test_document_key(doctype, series, key):
    row = make_row("aaa111111111", "a.pdf", "guessed", DocType=doctype, Series=series)
    assert pl.doc_key(row) == key


def test_series_keywords_name_the_doctype_and_series_apart():
    row = make_row("aaa111111111", "a.pdf", "guessed", DocType="article", Series="spt-journal",
                   ProductType="film-cameras", Manufacturer="Nikon", Model="FG")
    assert pl.build_keywords(row) == "Nikon, Nikon FG, article, spt-journal, film-cameras, repaircameras.org"


def test_identify_splits_series_from_doctype():
    assert pl.identify_doctype("SPT-ServiceNotes-NovDec1971.pdf") == ("issue", "spt-service-notes", True)
    assert pl.identify_doctype("repair-course-Lesson-4-text.pdf")[:2] == ("lesson", "national-camera")
    assert pl.identify_doctype("nikon-f3-service-manual.pdf") == ("service-manual", "", False)


@pytest.mark.parametrize("name, expected", [
    ("Nikon F2 design changes - service bulletin.pdf", "service-bulletin"),
    ("Olympus IS3-3000 - adjustment guide.pdf", "adjustment-guide"),
    ("Yashica Mat 124 Installation Guide 2020.pdf", "installation-guide"),
])
def test_new_document_kinds(name, expected):
    assert pl.identify_doctype(name)[0] == expected
    assert expected in [slug for slug, *_ in pl.DOC_TYPES]


def test_ia_metadata_names_the_series():
    row = make_row("aaa111111111", "a.pdf", "ready", DocType="article", Series="spt-journal",
                   Manufacturer="Nikon", Model="FG")
    pl.derive_row(row)
    meta = pl.build_ia_metadata(row)
    assert meta["series"] == "SPT Journal"
    # The series is its own field, so the document type is just what it is.
    assert meta["documenttype"] == "Article"
    assert row["Title"] == "Nikon FG SPT Article"
