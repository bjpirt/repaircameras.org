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
    return {"ProductType": "film-cameras", "DocType": "repair-manual", **kw}


def test_resolve_folds_names_and_uses_aliases(tmp_path):
    reg = sr.Registry(str(records(tmp_path)))
    assert reg.resolve("NIKKORMAT", "f-2") == "nikon/f2"            # make alias, folded model
    assert reg.resolve("Voigtlander", "bessamatic") == "voigtlander/bessamatic"
    assert reg.resolve("Nikon", "Various") is None and reg.resolve("Canon", "F2") is None


def test_suggest_is_the_typed_headline_as_an_id_or_a_proposal(tmp_path):
    reg = sr.Registry(str(records(tmp_path)))
    assert reg.suggest(row(Manufacturer="Nikkormat", Model="F-2")) == "nikon/f2"
    assert reg.suggest(row(Manufacturer="nikon", Model="F3HP")) == "(Nikon, F3HP, film-cameras)"
    assert reg.suggest(row(Manufacturer="Gossen", Model="Lunasix 3", ProductType="meters")) == \
        "(Gossen, Lunasix 3, meters)"


@pytest.mark.parametrize("kw", [dict(Manufacturer="Nikon", Model="Various"),
                                dict(Manufacturer="", Model="F2"),
                                dict(Manufacturer="SPT", Model="x", DocType="issue",
                                     Series="spt-journal")])
def test_some_rows_name_no_headline(tmp_path, kw):
    assert sr.Registry(str(records(tmp_path))).suggest(row(**kw)) == ""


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


def test_the_headline_owns_make_model_and_type(tmp_path):
    reg = sr.Registry(str(records(tmp_path)))
    r = row(Manufacturer="nikkormat", Model="md3", ProductType="film-cameras",
            Products="nikon/md-3, nikon/f2")
    assert sr.apply_headline(r, reg) == ["Manufacturer", "Model", "ProductType"]
    assert (r["Manufacturer"], r["Model"], r["ProductType"]) == \
        ("Nikon", "MD-3", "camera-accessories")
    assert sr.covered_names(r, reg) == [("Nikon", "F2")]
    # A proposed headline gives its own names; Various keeps what's typed
    r = row(Manufacturer="x", Model="y", Products="(Gossen, Lunasix 3, meters), nikon/f2")
    sr.apply_headline(r, reg)
    assert (r["Manufacturer"], r["Model"], r["ProductType"]) == ("Gossen", "Lunasix 3", "meters")
    r = row(Manufacturer="Nikon", Model="Various", Products="nikon/f2, nikon/md-3")
    assert sr.apply_headline(r, reg) == []
    assert sr.covered_names(r, reg) == [("Nikon", "F2"), ("Nikon", "MD-3")]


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
