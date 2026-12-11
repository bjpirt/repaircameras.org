"""Library documents: rows about no product (site_records.is_library), which the
site lists on /library/. A confirmed one needs its own title and description."""

import pytest

import process_library as pl
from conftest import make_row
from pipeline import site_records


def general(**kw):
    fields = dict(DocType="book", Source="third-party",
                  TitleOverride="Replacement Bellows for Folding Cameras",
                  DescriptionOverride="How to make and fit new bellows to a folding camera.")
    fields.update(kw)
    row = make_row("lib1", "s3/Bellows-Replacement.pdf", "guessed", **fields)
    pl.derive_row(row)
    return row


@pytest.mark.parametrize("fields,library", [
    ({"DocType": "book"}, True),
    ({"DocType": "guide", "Products": "  "}, True),
    ({"DocType": "guide", "Products": "nikon/f3"}, False),
    ({"DocType": "guide", "Products": "(Nikon, F3, film-cameras)"}, False),
    ({"DocType": "issue", "Series": "spt-journal"}, False),
    ({"DocType": "lesson", "Series": "national-camera"}, False),
])
def test_a_row_about_no_product_is_a_library_row(fields, library):
    assert site_records.is_library(make_row("x", "x.pdf", **fields)) is library


def test_a_library_row_is_named_and_filed_by_its_own_title():
    row = general()
    assert row["Title"] == "Replacement Bellows for Folding Cameras"
    assert row["Description"] == "How to make and fit new bellows to a folding camera."
    assert row["OutputPath"] == "library/replacement-bellows-for-folding-cameras.pdf"
    assert row["Author"] == ""                       # no make to credit; AuthorOverride sets it
    assert general(AuthorOverride="Daniel R. Mitchell")["Author"] == "Daniel R. Mitchell"


def test_a_library_row_needs_its_title_and_description_but_no_products():
    row = general()
    assert "Products" not in pl.required_for_process(row)
    assert [c for c in pl.required_for_process(row) if not row.get(c)] == []
    bare = general(TitleOverride="", DescriptionOverride="")
    assert [c for c in pl.required_for_process(bare) if not bare.get(c)] == [
        "TitleOverride", "DescriptionOverride"]
    product = general(Products="nikon/f3")
    assert pl.required_for_process(product) == pl.REQUIRED_FOR_PROCESS


@pytest.mark.parametrize("slug,display", [("book", "Book"), ("reference", "Reference"),
                                          ("report", "Report")])
def test_new_doc_types_are_known_and_articles(slug, display):
    assert slug in [d[0] for d in pl.DOC_TYPES]
    assert pl.doctype_display(slug) == display
    assert pl.doctype_to_category(slug) == "articles"
