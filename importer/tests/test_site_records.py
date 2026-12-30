"""pipeline/site_records: what the importer reads from the repo's data/ records."""

import pytest

import process_library as pl
from pipeline import site_records as sr


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def records(tmp_path):
    write(tmp_path / "data/makes/nikon.md", "---\nname: Nikon\naliases:\n  - Nikkormat\n---\n")
    write(tmp_path / "data/makes/voigtlander.md", '---\nname: "Voigtländer"\n---\n')
    write(tmp_path / "data/products/nikon/f2.md",
          "---\nmodel: F2\nproductType: film-cameras\n---\n\nThe F2.\n")
    write(tmp_path / "data/products/nikon/md-3.md",
          "---\nmodel: 'MD-3'\nproductType: camera-accessories\n---\n")
    write(tmp_path / "data/products/nikon/nikkor-50mm.md",
          "---\nmodel: Nikkor 50mm f/1.4\nproductType: lenses\n---\n")
    write(tmp_path / "data/products/voigtlander/bessamatic.md",
          "---\nmodel: Bessamatic\nproductType: film-cameras\n---\n")
    write(tmp_path / "data/series/spt-journal.md", "---\ntitle: SPT Journal\n---\n")
    return tmp_path


def test_product_ids_are_the_products_column_headline_first():
    assert sr.product_ids({"Products": "nikon/md-3, nikon/f2"}) == ["nikon/md-3", "nikon/f2"]
    assert sr.product_ids({"Products": ""}) == [] == sr.product_ids({})


def test_missing_products_are_ids_with_no_record(tmp_path):
    root = records(tmp_path)
    assert sr.missing_products(root, {"Products": "nikon/f2, nikon/f3"}) == ["nikon/f3"]


def test_has_series(tmp_path):
    root = records(tmp_path)
    assert sr.has_series(root, "spt-journal") and not sr.has_series(root, "camera-craftsman")


def test_frontmatter_reads_flat_scalars_unquoted(tmp_path):
    root = records(tmp_path)
    assert sr.frontmatter(root / "data/makes/voigtlander.md") == {"name": "Voigtländer"}
    assert sr.frontmatter(root / "data/makes/nikon.md") == {"name": "Nikon",
                                                             "aliases": ["Nikkormat"]}
    write(tmp_path / "x.md", "no frontmatter")
    assert sr.frontmatter(tmp_path / "x.md") == {}


def test_make_model_pairs_name_the_make_and_leave_out_lenses(tmp_path):
    root = records(tmp_path)
    assert sr.make_model_pairs(root) == [["Nikon", "F2"], ["Nikon", "MD-3"],
                                         ["Voigtländer", "Bessamatic"]]


def test_models_are_identified_from_the_product_records(tmp_path):
    tax = pl.Taxonomy(sr.make_model_pairs(records(tmp_path)))
    assert tax.best_model_in_make("nikon md 3 instructions", "Nikon") == "MD-3"
    assert tax.global_model("bessamatic repair") == ("Voigtländer", "Bessamatic")


# -- names -------------------------------------------------------------------------

@pytest.mark.parametrize("name, key", [("AE-1", "ae1"), ("Voigtländer", "voigtlander"),
                                       ("Rolleiflex 2.8F", "rolleiflex28f"), ("Straße", "strasse")])
def test_name_key(name, key):
    assert sr.name_key(name) == key


@pytest.mark.parametrize("text, slug", [("EF 24mm f/2.8", "ef-24mm-f2-8"),
                                        ("Voigtländer", "voigtlander"), ("M.AC Box", "m-ac-box")])
def test_slugify_matches_the_sites(text, slug):
    assert sr.slugify(text) == slug


@pytest.mark.parametrize("value, written", [
    ("F2", "F2"), ("35 DC", "35 DC"), ("1, 2 and 3 Shutters", "1, 2 and 3 Shutters"),
    ("139", '"139"'), ("1.5", '"1.5"'), ("No", '"No"'), ("true", '"true"'),
    ("*ist", '"*ist"'), ("- x", '"- x"'), ("A: B", '"A: B"'), ("Voigtländer", "Voigtländer"),
])
def test_yaml_scalar_quotes_what_yaml_would_read_otherwise(value, written):
    assert sr.yaml_scalar(value) == written


def test_frontmatter_reads_back_what_write_record_writes(tmp_path):
    path = tmp_path / "r.md"
    fields = {"model": "139", "productType": "film-cameras", "aliases": ["*ist", "Nikon's"]}
    sr.write_record(str(path), fields)
    assert sr.frontmatter(path) == fields


def test_set_field_changes_one_line_only(tmp_path):
    path = tmp_path / "r.md"
    path.write_text("---\nmodel: F2\nproductType: meters\naliases:\n  - X\n---\n\nThe F2.\n")
    sr.set_field(str(path), "productType", "camera-accessories")
    assert path.read_text() == ("---\nmodel: F2\nproductType: camera-accessories\naliases:\n"
                                "  - X\n---\n\nThe F2.\n")


# -- the registry --------------------------------------------------------------------

def row(**kw):
    return {"DocType": "repair-manual", **kw}


def test_resolve_folds_names_and_uses_aliases(tmp_path):
    reg = sr.Registry(str(records(tmp_path)))
    assert reg.resolve("NIKKORMAT", "f-2") == "nikon/f2"            # make alias, folded model
    assert reg.resolve("Voigtlander", "bessamatic") == "voigtlander/bessamatic"
    assert reg.resolve("Nikon", "Various") is None and reg.resolve("Canon", "F2") is None


@pytest.mark.parametrize("kw", [dict(Products=""),
                                dict(Products="nikon/f2", DocType="issue", Series="spt-journal"),
                                dict(Products="nikon/f9")])          # an id with no record
def test_some_rows_are_about_no_product(tmp_path, kw):
    assert sr.product_of(row(**kw), sr.Registry(str(records(tmp_path)))) == ("", "", "")


def test_entries_are_ids_and_proposals():
    value = "(Nikon, F3HP, film-cameras), nikon/f2,  (Gossen, Lunasix 3, meters)"
    assert sr.parse_entries(value) == [("Nikon", "F3HP", "film-cameras"), "nikon/f2",
                                       ("Gossen", "Lunasix 3", "meters")]
    assert sr.join_entries(sr.parse_entries(value + ", nikon/f2, (nikon, f3-hp, lenses)")) == \
        "(Nikon, F3HP, film-cameras), nikon/f2, (Gossen, Lunasix 3, meters)"
    assert sr.parse_entries("(Sigma, 24-60mm f/2.8 EX DG (Nikon), lenses), sigma/x") == \
        [("Sigma", "24-60mm f/2.8 EX DG (Nikon)", "lenses"), "sigma/x"]
    r = {"Products": value, "RelatedProducts": "nikon/md-3, (Nikon, F9, film-cameras)"}
    assert sr.all_ids(r) == ["nikon/f2", "nikon/md-3"]
    assert len(sr.proposals(r)) == 3


def test_missing_products_cover_both_lists(tmp_path):
    root = records(tmp_path)
    assert sr.missing_products(root, {"Products": "nikon/f2",
                                      "RelatedProducts": "nikon/f3, (Nikon, F9, film-cameras)"}) \
        == ["nikon/f3"]


def test_a_row_is_about_its_first_product(tmp_path):
    reg = sr.Registry(str(records(tmp_path)))
    r = row(Products="nikon/md-3, nikon/f2")
    assert sr.product_of(r, reg) == ("Nikon", "MD-3", "camera-accessories")
    assert sr.covered_names(r, reg) == [("Nikon", "F2")]
    # A proposal gives its own names
    r = row(Products="(Gossen, Lunasix 3, meters), nikon/f2")
    assert sr.product_of(r, reg) == ("Gossen", "Lunasix 3", "meters")
    # An issue covers all its products, about none of them
    r = row(DocType="issue", Series="spt-journal", Products="nikon/f2, nikon/md-3")
    assert sr.covered_names(r, reg) == [("Nikon", "F2"), ("Nikon", "MD-3")]


def test_current_registry_is_read_again_only_when_a_record_changes(tmp_path):
    root = str(records(tmp_path))
    first = sr.current_registry(root)
    assert sr.current_registry(root) is first
    write(tmp_path / "data/products/nikon/fm.md", "---\nmodel: FM\nproductType: film-cameras\n---\n")
    added = sr.current_registry(root)
    assert added is not first and added.resolve("Nikon", "FM") == "nikon/fm"
    write(tmp_path / "data/products/nikon/fm.md", "---\nmodel: FM2\nproductType: film-cameras\n---\n")
    assert sr.current_registry(root).names("nikon/fm") == ("Nikon", "FM2")
    (tmp_path / "data/makes/voigtlander.md").unlink()
    assert "voigtlander" not in sr.current_registry(root).makes


def test_using_reads_rows_from_other_records(tmp_path):
    reg = sr.Registry(str(records(tmp_path)))
    with sr.using(reg):
        assert sr.product_of(row(Products="nikon/f2")) == ("Nikon", "F2", "film-cameras")
    assert sr.default_registry() is not reg


def test_create_product_resolves_first_then_writes(tmp_path):
    root = str(records(tmp_path))
    assert sr.create_product(root, "Nikkormat", "f-2", "lenses") == ("nikon/f2", [])
    assert sr.create_product(root, "Gossen", "Lunasix 3", "meters", dry_run=True) == \
        ("gossen/lunasix-3", ["data/makes/gossen.md", "data/products/gossen/lunasix-3.md"])
    assert not (tmp_path / "data/makes/gossen.md").exists()
    sr.create_product(root, "Gossen", "Lunasix 3", "meters", aliases=["Luna-Pro"])
    assert sr.frontmatter(tmp_path / "data/makes/gossen.md") == {"name": "Gossen"}
    assert sr.frontmatter(tmp_path / "data/products/gossen/lunasix-3.md") == \
        {"model": "Lunasix 3", "productType": "meters", "aliases": ["Luna-Pro"]}
    with pytest.raises(ValueError, match="product type"):
        sr.create_product(root, "Nikon", "F9", "cameras")


def test_realise_proposals_swaps_each_for_its_id(tmp_path):
    root = str(records(tmp_path))
    r = row(Products="(Nikon, F3HP, film-cameras), nikon/f2",
            RelatedProducts="(nikkormat, F2, film-cameras)")
    assert sr.realise_proposals(root, dict(r), dry_run=True) == ["data/products/nikon/f3hp.md"]
    assert sr.realise_proposals(root, r) == ["data/products/nikon/f3hp.md"]
    assert (r["Products"], r["RelatedProducts"]) == ("nikon/f3hp, nikon/f2", "nikon/f2")


def test_reclassifying_and_aliasing_a_product(tmp_path):
    root = str(records(tmp_path))
    sr.set_product_type(root, "nikon/md-3", "film-cameras")
    assert sr.frontmatter(tmp_path / "data/products/nikon/md-3.md")["productType"] == \
        "film-cameras"
    with pytest.raises(ValueError):
        sr.set_product_type(root, "nikon/md-3", "cameras")
    assert sr.add_aliases(root, "nikon/f2", ["F-2", "F2 Photomic"]) == ["F2 Photomic"]
    text = (tmp_path / "data/products/nikon/f2.md").read_text()
    assert "aliases:\n  - F2 Photomic\n" in text and text.endswith("The F2.\n")


def test_set_list_with_nothing_removes_the_field(tmp_path):
    path = tmp_path / "r.md"
    path.write_text("---\nmodel: X\naliases:\n  - Y\nproductType: lenses\n---\n\nBody.\n")
    sr.set_list(str(path), "aliases", [])
    assert path.read_text() == "---\nmodel: X\nproductType: lenses\n---\n\nBody.\n"
    sr.set_list(str(path), "aliases", [])
    assert path.read_text() == "---\nmodel: X\nproductType: lenses\n---\n\nBody.\n"


# -- specs ---------------------------------------------------------------------------

LENS = """---
model: Zoom-Nikkor
productType: lenses
styles:
  - zoom
mounts:
  - nikon-f
focalLength:
  min: 70
  max: 210
maxAperture: 4
aliases:
  - E Zoom
troubleshooting:
  - symptom: Oil
    cause: Age
    solution: Clean it
---

A zoom.
"""


def test_frontmatter_reads_a_map_of_scalars(tmp_path):
    write(tmp_path / "r.md", LENS)
    record = sr.frontmatter(tmp_path / "r.md")
    assert record["focalLength"] == {"min": "70", "max": "210"}
    assert record["maxAperture"] == "4" and record["aliases"] == ["E Zoom"]


def test_set_specs_replaces_them_all_and_nothing_else(tmp_path):
    root = str(records(tmp_path))
    path = tmp_path / "data/products/nikon/zoom.md"
    write(path, LENS)
    sr.set_specs(root, "nikon/zoom", {"styles": ["macro"], "focalLength": "55"})
    head, rest = LENS.split("styles:")[0], LENS[LENS.index("aliases:"):]
    assert path.read_text() == \
        f"{head}styles:\n  - macro\nfocalLength:\n  min: 55\n  max: 55\n{rest}"
    sr.set_specs(root, "nikon/zoom", {})
    assert path.read_text() == head + rest
    with pytest.raises(ValueError, match="slr"):
        sr.set_specs(root, "nikon/zoom", {"styles": ["slr"]})
    assert path.read_text() == head + rest


def test_reclassifying_takes_off_what_the_new_type_cant_have(tmp_path):
    root = str(records(tmp_path))
    path = tmp_path / "data/products/nikon/zoom.md"
    write(path, LENS)
    assert sr.set_product_type(root, "nikon/zoom", "film-cameras") == \
        ["Zoom", "focal length", "aperture"]
    assert path.read_text() == LENS.replace("lenses", "film-cameras").replace(
        "styles:\n  - zoom\n", "").replace(
        "focalLength:\n  min: 70\n  max: 210\nmaxAperture: 4\n", "")


NOTES = "specsChecked:\n  film: \"unsure: no box\"\n  mounts: \"none: fixed lens\"\n"


def test_notes_on_blank_specs_go_when_filled_in_or_reclassified(tmp_path):
    root = str(records(tmp_path))
    path = tmp_path / "data/products/nikon/one.md"
    head = "---\nmodel: One\nproductType: film-cameras\n"
    write(path, f"{head}{NOTES}---\n\nBody.\n")
    sr.set_product_type(root, "nikon/one", "film-cameras")             # as it is already
    sr.set_specs(root, "nikon/one", {})
    assert path.read_text() == f"{head}{NOTES}---\n\nBody.\n"
    sr.add_aliases(root, "nikon/one", ["1"])
    assert path.read_text() == f"{head}{NOTES}aliases:\n  - \"1\"\n---\n\nBody.\n"
    sr.set_specs(root, "nikon/one", {"film": ["120"]})
    assert sr.frontmatter(path)["specsChecked"] == {"mounts": "none: fixed lens"}
    sr.set_product_type(root, "nikon/one", "cine-cameras")
    assert "specsChecked" not in path.read_text()


def test_a_new_product_has_its_specs(tmp_path):
    root = str(records(tmp_path))
    sr.create_product(root, "Nikon", "FE", "film-cameras", ["FE Black"],
                      {"styles": ["slr"], "film": ["120"]})
    path = tmp_path / "data/products/nikon/fe.md"
    text = ("---\nmodel: FE\nproductType: film-cameras\nstyles:\n  - slr\nfilm:\n"
            "  - \"120\"\naliases:\n  - FE Black\n---\n\n\n")
    assert path.read_text() == text


def test_aliases_are_added_after_the_specs(tmp_path):
    root = str(records(tmp_path))
    path = tmp_path / "data/products/nikon/zoom.md"
    write(path, LENS.replace("aliases:\n  - E Zoom\n", ""))
    sr.add_aliases(root, "nikon/zoom", ["E Zoom"])
    assert path.read_text() == LENS
