"""pipeline/site_records: what the importer reads from the repo's data/ records."""

import json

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
    assert sr.frontmatter(root / "data/makes/nikon.md") == {"name": "Nikon"}    # lists skipped
    write(tmp_path / "x.md", "no frontmatter")
    assert sr.frontmatter(tmp_path / "x.md") == {}


def test_make_model_pairs_name_the_make_and_leave_out_lenses(tmp_path):
    root = records(tmp_path)
    assert sr.make_model_pairs(root) == [["Nikon", "F2"], ["Nikon", "MD-3"],
                                         ["Voigtländer", "Bessamatic"]]


def test_rebuild_taxonomy_writes_the_pairs(tmp_path):
    root = records(tmp_path)
    out = tmp_path / "taxonomy.json"
    assert pl.rebuild_taxonomy(str(root), str(out)) == 3
    assert json.loads(out.read_text())["pairs"][0] == ["Nikon", "F2"]
