"""tools/set_products.py: the Products column from the product migration."""

import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "tools"))
import set_products  # noqa: E402
from conftest import read_library  # noqa: E402


def write(tmp_path, data):
    path = tmp_path / "document-products.json"
    path.write_text(json.dumps(data))
    return str(path)


def test_sets_products_headline_first_and_blanks_the_rest(library, tmp_path, capsys):
    path = write(tmp_path, {"aaa000000001": ["nikon/md-3", "nikon/f2"]})
    assert set_products.main([path]) == 0
    rows = read_library()
    assert rows["aaa000000001"]["Products"] == "nikon/md-3, nikon/f2"
    assert all(r["Products"] == "" for fid, r in rows.items() if fid != "aaa000000001")
    assert "changed Products on 1 row" in capsys.readouterr().out


def test_running_again_changes_nothing(library, tmp_path, capsys):
    path = write(tmp_path, {"aaa000000001": ["nikon/f2"]})
    set_products.main([path])
    capsys.readouterr()
    set_products.main([path])
    assert "changed Products on 0 row" in capsys.readouterr().out


def test_a_dry_run_writes_nothing(library, tmp_path, capsys):
    before = read_library()
    set_products.main([write(tmp_path, {"aaa000000001": ["nikon/f2"]}), "--dry-run"])
    assert read_library() == before
    assert "would change Products on 1 row" in capsys.readouterr().out


def test_refuses_a_file_naming_rows_the_library_lacks(library, tmp_path, capsys):
    before = read_library()
    assert set_products.main([write(tmp_path, {"nope00000000": ["nikon/f2"]})]) == 1
    assert read_library() == before
