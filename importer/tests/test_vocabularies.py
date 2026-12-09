"""The shared vocabularies in taxonomy/, and what the importer builds from them."""

import json
import os
import shutil

import pytest

import process_library as pl
import vocabularies
from pipeline import site_pages


@pytest.fixture
def taxonomy_copy(tmp_path):
    """A writable copy of taxonomy/, schemas included."""
    copy = tmp_path / "taxonomy"
    shutil.copytree(vocabularies.TAXONOMY_DIR, copy)
    return copy


def test_every_file_loads():
    for name in ["product-types", "product-type-guesses", "doc-types", "series",
                 "doc-type-guesses", "makes", "topics"]:
        vocabularies.load(name)


def test_an_invalid_file_names_itself_and_the_problem(taxonomy_copy):
    path = taxonomy_copy / "doc-types.json"
    doc_types = json.loads(path.read_text())
    doc_types[0]["catgory"] = "manuals"
    del doc_types[1]["hint"]
    path.write_text(json.dumps(doc_types))

    with pytest.raises(vocabularies.TaxonomyError) as error:
        vocabularies.load("doc-types", str(taxonomy_copy))
    message = str(error.value)
    assert message.startswith(f"{os.path.join(str(taxonomy_copy), 'doc-types.json')} is invalid: ")
    assert "0: Additional properties are not allowed ('catgory' was unexpected)" in message
    assert "1: 'hint' is a required property" in message


def test_series_documents():
    assert pl.SERIES_DOCS == {
        "spt-journal-issue": ("issue", "spt-journal"),
        "spt-journal-article": ("article", "spt-journal"),
        "spt-service-notes-issue": ("issue", "spt-service-notes"),
        "camera-craftsman-issue": ("issue", "camera-craftsman"),
        "camera-craftsman-article": ("article", "camera-craftsman"),
        "national-camera-lesson": ("lesson", "national-camera"),
        "national-camera-guide": ("guide", "national-camera"),
        "national-camera-article": ("article", "national-camera"),
    }
    assert pl.PUBLICATION_ISSUE_TYPES == {"spt-journal-issue", "spt-service-notes-issue",
                                          "camera-craftsman-issue"}
    assert pl.doctype_display("national-camera-guide") == "National Camera Guide"


def test_a_series_category_overrides_its_doc_types():
    # A National Camera guide is course material, filed with the manuals; a guide
    # on its own is an article. A periodical's documents are publications.
    assert pl.doctype_to_category("national-camera-guide") == "manuals"
    assert pl.doctype_to_category("guide") == "articles"
    assert pl.doctype_to_category("spt-journal-article") == "publications"


def test_makes_are_guessed_with_their_aliases():
    tax = pl.Taxonomy(pl.TAXONOMY_PATH, makes=[{"name": "Fuji", "aliases": ["Fujica"]},
                                               {"name": "Sigma"}])
    assert tax.find_make("fujica st801 service manual") == "Fuji"
    assert tax.find_make("sigma 24mm parts") == "Sigma"
    assert tax.find_make("vivitar 283 flash") == ""


def test_makes_without_camera_pages_are_guessed():
    # Lens makers come from makes.json, though taxonomy.json has no models for them.
    assert pl.guess_make_model("Sigma-SA7n-Parts.pdf", "")[0] == "Sigma"


@pytest.mark.parametrize("name, expected", [
    ("Gossen-Lunasix-3.pdf", "meters"),
    ("Nikon-SB-24-service.pdf", "flashes"),
    ("Kodak-Flash-Supermatic-shutter.pdf", "shutters"),
    ("Nikon-50mm-f14.pdf", "lenses"),
    ("Pentax-MX-service.pdf", "film-cameras"),
])
def test_product_type_guesses(name, expected):
    assert pl.guess_product_type(name) == expected


def test_site_sections_come_from_product_types():
    assert site_pages.SECTION_BY_TYPE["lenses"] == site_pages.LENSES
    assert site_pages.SECTION_BY_TYPE["shutters"] == site_pages.SHUTTERS
    assert site_pages.SECTION_BY_TYPE["flashes"] == site_pages.CAMERAS
