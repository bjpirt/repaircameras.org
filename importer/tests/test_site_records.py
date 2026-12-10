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


def test_suggest_puts_the_headline_first_then_covered(tmp_path):
    reg = sr.Registry(str(records(tmp_path)))
    ids, unresolved = reg.suggest(row(Manufacturer="Nikon", Model="MD-3",
                                      CamerasCovered="(Nikon, F2), (Nikon, F3), (Nikon, MD-3)"))
    assert ids == ["nikon/md-3", "nikon/f2"] and unresolved == ["Nikon F3"]


def test_a_new_headline_gets_an_id_and_a_new_make_its_name(tmp_path):
    reg = sr.Registry(str(records(tmp_path)))
    head = reg.headline(row(Manufacturer="Nikon", Model="F3HP"))
    assert (head["id"], head["new_product"], head["new_make"]) == ("nikon/f3hp", True, False)
    head = reg.headline(row(Manufacturer="Gossen", Model="Lunasix 3"))
    assert (head["id"], head["make_name"], head["new_make"]) == \
        ("gossen/lunasix-3", "Gossen", True)


@pytest.mark.parametrize("kw", [dict(Manufacturer="Nikon", Model="Various"),
                                dict(Manufacturer="", Model="F2"),
                                dict(Manufacturer="SPT", Model="x", DocType="issue",
                                     Series="spt-journal")])
def test_some_rows_name_no_headline(tmp_path, kw):
    assert sr.Registry(str(records(tmp_path))).headline(row(**kw)) is None


def test_create_headline_writes_only_the_headline(tmp_path):
    root = str(records(tmp_path))
    r = row(Manufacturer="Gossen", Model="Lunasix 3", ProductType="meters",
            Products="gossen/lunasix-3, nikon/f9")
    assert sr.create_headline(root, r, dry_run=True) == ["data/makes/gossen.md",
                                                         "data/products/gossen/lunasix-3.md"]
    assert not (tmp_path / "data/makes/gossen.md").exists()
    sr.create_headline(root, r)
    assert sr.frontmatter(tmp_path / "data/products/gossen/lunasix-3.md") == \
        {"model": "Lunasix 3", "productType": "meters"}
    assert sr.unmade_products(root, r) == ["nikon/f9"]
    # Products not led by the headline: nothing is made
    assert sr.create_headline(root, row(Manufacturer="Nikon", Model="F9",
                                        Products="nikon/f2, nikon/f9")) == []


def test_reclassify_and_type_mismatch(tmp_path):
    root = str(records(tmp_path))
    r = row(Manufacturer="Nikon", Model="MD-3", Products="nikon/md-3", ProductType="cameras")
    assert sr.type_mismatch(root, r) == ("nikon/md-3", "camera-accessories")   # cameras → film
    assert sr.reclassify(root, r) == ("nikon/md-3", "camera-accessories")
    assert sr.frontmatter(tmp_path / "data/products/nikon/md-3.md")["productType"] == "film-cameras"
    assert sr.type_mismatch(root, r) is None
