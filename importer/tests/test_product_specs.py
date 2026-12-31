"""pipeline/product_specs: a product's styles, film, mounts, focal length and aperture."""

import glob
import os

import pytest

import vocabularies
from pipeline import product_specs as ps
from pipeline import site_records as sr

ZOOM = {"styles": ["zoom"], "mounts": ["nikon-f"], "focalLength": {"min": 70, "max": 210},
        "maxAperture": 4}


def test_every_record_reads_back_as_written(tmp_path):
    """The real records, with the notes on their blanks: allowed by these rules as by the site's (lib/productSpecs.ts),
    the same through the app's form, and written back unchanged."""
    paths = glob.glob(os.path.join(vocabularies.REPO_ROOT, sr.PRODUCTS_DIR, "*", "*.md"))
    assert len(paths) > 1000
    copy = tmp_path / "copy.md"
    for path in paths:
        record = sr.frontmatter(path)
        specs = ps.read(record)
        assert ps.parse(record["productType"], ps.form(specs)) == specs, path
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        copy.write_text(text, encoding="utf-8")
        checked = ps.read_checked(record)
        assert ps.still_blank({f: ps.note(f, n) for f, n in checked.items()}, specs) == checked, path
        assert set(checked) <= set(ps.fields(record["productType"])), path
        sr.write_specs(str(copy), specs, checked)
        assert copy.read_text(encoding="utf-8") == text, path


def test_choices_follow_the_type():
    film_camera = ps.choices("film-cameras")
    assert film_camera["styles"]["slr"] == "SLR" and "35mm" in film_camera["film"]
    assert "zoom" not in film_camera["styles"] and "nikon-f" in film_camera["mounts"]
    assert ps.choices("lenses")["film"] == {}
    assert ps.choices("tools") == {"styles": {}, "film": {}, "mounts": {}}
    offered = ps.vocabulary(["lenses", "tools"])
    assert offered["lenses"]["lens"] and ["zoom", "Zoom"] in offered["lenses"]["styles"]
    assert offered["tools"] == {"styles": [], "film": [], "mounts": [], "lens": False}


@pytest.mark.parametrize("typed,focal", [
    ("50", {"min": 50, "max": 50}), ("50mm", {"min": 50, "max": 50}),
    ("70-210", {"min": 70, "max": 210}), ("70 – 210 mm", {"min": 70, "max": 210}),
    ("37.5", {"min": 37.5, "max": 37.5}),
])
def test_focal_lengths_as_typed(typed, focal):
    assert ps.parse("lenses", {"focalLength": typed}) == {"focalLength": focal}


@pytest.mark.parametrize("typed,value", [("2.8", 2.8), ("4.0", 4), ("f/1.4", 1.4), ("F2", 2)])
def test_apertures_as_typed(typed, value):
    assert ps.parse("lenses", {"maxAperture": typed}) == {"maxAperture": value}


@pytest.mark.parametrize("ptype,fields,problem", [
    ("lenses", {"focalLength": "210-70"}, "focal length"),
    ("lenses", {"focalLength": "long"}, "focal length"),
    ("lenses", {"focalLength": "0"}, "focal length"),
    ("lenses", {"maxAperture": "0"}, "f-number"),
    ("lenses", {"styles": ["slr"]}, "styles: slr isn't one for lenses"),
    ("tools", {"mounts": ["nikon-f"]}, "mounts: nikon-f isn't one for tools"),
    ("film-cameras", {"focalLength": "50"}, "only lenses"),
])
def test_what_a_type_cant_have_is_refused(ptype, fields, problem):
    with pytest.raises(ValueError, match=problem):
        ps.parse(ptype, fields)


def test_blank_fields_are_left_out_and_repeats_dropped():
    assert ps.parse("lenses", ps.form({})) == {} == ps.parse("tools", {})
    assert ps.parse("film-cameras", {"film": ["120", "120"]}) == {"film": ["120"]}


def test_fit_keeps_what_the_new_type_has():
    assert ps.fit("lenses", ZOOM) == (ZOOM, [])
    assert ps.fit("film-cameras", ZOOM) == ({"mounts": ["nikon-f"]},
                                            ["Zoom", "focal length", "aperture"])
    assert ps.fit("tools", {"film": ["35mm"]}) == ({}, ["35mm / 135"])


def test_summary():
    assert ps.summary("lenses", ZOOM) == "Zoom · Nikon F · 70-210mm · f/4"
    assert ps.summary("lenses", {}) == ""
