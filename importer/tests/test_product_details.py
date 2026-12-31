"""identify --products: finding products' missing details and writing the answers."""

import json

import pytest

import process_library as pl
import product_details as pd
import vocabularies
from conftest import make_row, read_library
from pipeline import site_records as sr

RECORDS = {
    "makes/agfa": "---\nname: Agfa\n---\n",
    "makes/nikon": "---\nname: Nikon\n---\n",
    "products/agfa/isolette": "---\nmodel: Isolette\nproductType: film-cameras\nstyles:\n"
                              "  - folding\naliases:\n  - Isolette L\n---\n\nA folder.\n",
    "products/agfa/memo": "---\nmodel: Memo\nproductType: film-cameras\nstyles:\n  - folding\n"
                          "specsChecked:\n  film: \"unsure: its own cassettes\"\n"
                          "  mounts: fixed\n---\n\n\n",
    "products/nikon/md-3": "---\nmodel: MD-3\nproductType: tools\n---\n\n\n",
    "products/nikon/zoom": "---\nmodel: Zoom\nproductType: lenses\nstyles:\n  - zoom\nmounts:\n"
                           "  - nikon-f\n---\n\nIt zooms.\n",
}


@pytest.fixture
def checkout(tmp_path):
    for name, text in RECORDS.items():
        path = tmp_path / "data" / f"{name}.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    with sr.using(sr.Registry(str(tmp_path))):
        yield tmp_path


def text_of(checkout, pid):
    return (checkout / "data/products" / f"{pid}.md").read_text()


def cli(capsys, *argv):
    with pytest.raises(SystemExit) as exit_:
        pl.main(["identify", *argv])
    return exit_.value.code, capsys.readouterr().out


def answer(checkout, *answers, **kwargs):
    return pd.write_answers(str(checkout), list(answers), **kwargs)


# -- listing -------------------------------------------------------------------------

def test_lists_products_with_a_blank_nobody_has_looked_up(checkout):
    registry = sr.default_registry()
    find = lambda **kw: pd.products_to_find(registry, 10, **kw)
    assert find() == ["agfa/isolette", "nikon/zoom"]
    assert pd.products_to_find(registry, 1) == ["agfa/isolette"]
    assert find(product_type="lenses") == ["nikon/zoom"] == find(only="Zoom")
    assert find(unsure=True) == ["agfa/memo"]
    assert pd.to_find(registry.products["agfa/memo"]) == {"film": "unsure: its own cassettes"}
    assert pd.to_find(registry.products["nikon/zoom"]) == {"focalLength": "", "maxAperture": ""}


def test_the_list_gives_each_product_and_its_documents(checkout, isolate_paths, capsys):
    (isolate_paths["INCOMING"] / "a.pdf").write_text("pdf")
    pl.save_library([
        make_row("a1", "a.pdf", "guessed", Products="agfa/isolette", Title="Isolette Manual"),
        make_row("a2", "gone.pdf", "processed", Products="nikon/zoom, agfa/isolette",
                 Title="Two", ArchiveId="repaircameras-two"),
        make_row("a3", "b.pdf", "duplicate", Products="agfa/isolette"),
        make_row("a4", "c.pdf", "guessed", Products="nikon/zoom", RelatedProducts="agfa/isolette"),
    ])
    before = read_library()
    code, out = cli(capsys, "--products", "--list", "5", "--only", "isolette")
    [item] = json.loads(out)
    assert code == 0 and read_library() == before
    assert not isolate_paths["BACKUP_DIR"].exists()              # nothing is going to change it
    documents = item.pop("documents")
    assert item == {"id": "agfa/isolette", "make": "Agfa", "model": "Isolette",
                    "productType": "film-cameras", "aliases": ["Isolette L"],
                    "description": "A folder.", "has": {"styles": ["folding"]},
                    "find": ["film", "mounts"], "notes": {}}
    assert [(d["title"], d.get("path"), d.get("url")) for d in documents] == [
        ("Isolette Manual", str(isolate_paths["INCOMING"] / "a.pdf"), None),
        ("Two", None, "https://archive.org/details/repaircameras-two")]


def test_the_unsure_list_gives_the_notes(checkout, capsys):
    pl.save_library([make_row("a1", "a.pdf")])
    [item] = json.loads(cli(capsys, "--products", "--list", "5", "--unsure")[1])
    assert item["id"] == "agfa/memo" and item["notes"] == {"film": "unsure: its own cassettes"}


def test_a_listed_product_comes_with_its_unsure_details_too(checkout):
    path = checkout / "data/products/agfa/memo.md"
    path.write_text(path.read_text().replace("  mounts: fixed\n", ""))
    registry = sr.Registry(str(checkout))
    assert "agfa/memo" in pd.products_to_find(registry, 10)
    item = pd.work_item(registry, "agfa/memo", [])
    assert item["find"] == ["film", "mounts"]
    assert item["notes"] == {"film": "unsure: its own cassettes"}


# -- writing -------------------------------------------------------------------------

def test_an_answer_fills_blanks_and_notes_the_rest(checkout):
    done, skipped = answer(checkout, {"id": "agfa/isolette", "set": {"film": ["120"]},
                                      "blank": {"mounts": 'none:  fixed\n"lens"'}})
    assert done == [("agfa/isolette", {"film": ["120"]}, {"mounts": "none: fixed 'lens'"}, [])]
    assert not skipped
    assert text_of(checkout, "agfa/isolette") == (
        "---\nmodel: Isolette\nproductType: film-cameras\nstyles:\n  - folding\nfilm:\n"
        "  - \"120\"\nspecsChecked:\n  mounts: \"none: fixed 'lens'\"\naliases:\n"
        "  - Isolette L\n---\n\nA folder.\n")
    assert pd.products_to_find(sr.Registry(str(checkout)), 10) == ["nikon/zoom"]


@pytest.mark.parametrize("word", ["fixed", "board"])
def test_a_camera_with_no_mount_says_so_in_a_word(checkout, word):
    answer(checkout, {"id": "agfa/isolette", "set": {"film": ["120"]}, "blank": {"mounts": word}})
    assert f"specsChecked:\n  mounts: {word}\naliases:" in text_of(checkout, "agfa/isolette")


def test_what_a_product_has_is_never_overwritten(checkout):
    before = text_of(checkout, "nikon/zoom")
    [(_, found, notes, warnings)], _ = answer(
        checkout, {"id": "nikon/zoom", "set": {"styles": ["macro"]}, "blank": {"mounts": "none: x"}})
    assert (found, notes) == ({}, {}) and text_of(checkout, "nikon/zoom") == before
    assert warnings == ["styles was filled in already, so it's left as it is",
                        "mounts was filled in already, so it's left as it is",
                        "no answer for focalLength, so it will be listed again",
                        "no answer for maxAperture, so it will be listed again"]


def test_settling_an_unsure_one_replaces_its_note(checkout):
    answer(checkout, {"id": "agfa/memo", "set": {"film": ["35mm"]}})
    record = sr.frontmatter(checkout / "data/products/agfa/memo.md")
    assert record["film"] == ["35mm"] and record["specsChecked"] == {"mounts": "fixed"}
    answer(checkout, {"id": "agfa/memo", "blank": {"mounts": "unsure: perhaps not"}})
    record = sr.frontmatter(checkout / "data/products/agfa/memo.md")
    assert record["specsChecked"] == {"mounts": "unsure: perhaps not"}


@pytest.mark.parametrize("bad,reason", [
    ({"id": "nikon/f9"}, "no product"),
    ({"id": "../makes/nikon"}, "no product"),
    ({"id": "agfa/isolette", "set": {"film": ["135"]}}, "135 isn't one"),
    ({"id": "agfa/isolette", "set": {"film": "120"}}, "should be a list"),
    ({"id": "agfa/isolette", "set": {"maxAperture": "2"}}, "maxAperture isn't one of its details"),
    ({"id": "nikon/md-3", "blank": {"mounts": "none: x"}}, "it has none"),
    ({"id": "agfa/isolette", "blank": {"mounts": "fixed lens"}}, "should be 'fixed', 'board', or"),
    ({"id": "agfa/isolette", "blank": {"film": "fixed"}}, "should be 'none: '"),
    ({"id": "agfa/isolette", "set": {"film": ["120"]}, "blank": {"film": "none: x"}}, "both"),
    ({"id": "nikon/zoom", "set": {"focalLength": "210-70"}}, "focal length"),
])
def test_a_bad_answer_is_skipped_and_the_rest_written(checkout, bad, reason):
    before = {p: text_of(checkout, p) for p in ("agfa/isolette", "nikon/md-3", "nikon/zoom")}
    done, skipped = answer(checkout, bad, {"id": "agfa/memo", "set": {"film": ["35mm"]}})
    assert [d[0] for d in done] == ["agfa/memo"] and reason in skipped[bad["id"]]
    assert {p: text_of(checkout, p) for p in before} == before


def test_answers_from_a_file(checkout, tmp_path, capsys):
    path = tmp_path / "answers.json"
    path.write_text(json.dumps([
        {"id": "nikon/zoom", "set": {"focalLength": "70-210", "maxAperture": 4}},
        {"id": "nikon/f9"}]))
    before = text_of(checkout, "nikon/zoom")
    code, out = cli(capsys, "--products", "--answers", str(path), "--dry-run")
    assert code == 0 and "would save 1, 1 skipped" in out and text_of(checkout, "nikon/zoom") == before
    _, out = cli(capsys, "--products", "--answers", str(path))
    assert "nikon/zoom: focalLength 70-210; maxAperture 4\n" in out
    assert "skipped nikon/f9: no product has this id" in out and "saved 1, 1 skipped" in out
    assert "focalLength:\n  min: 70\n  max: 210\nmaxAperture: 4\n" in text_of(checkout, "nikon/zoom")


@pytest.mark.parametrize("contents", ["{", "{}", '[{"set": {}}]', '[{"id": "a/b", "set": []}, 1]'])
def test_a_malformed_file_writes_nothing(checkout, tmp_path, capsys, contents):
    path = tmp_path / "answers.json"
    path.write_text(contents)
    assert cli(capsys, "--products", "--answers", str(path))[0] == 1


# -- the brief and the command -----------------------------------------------------------

def test_the_brief_lists_every_choice(capsys):
    code, brief = cli(capsys, "--products", "--brief")
    slugs = [e["slug"] for e in vocabularies.MOUNTS + vocabularies.FILM]
    slugs += [s["slug"] for t in vocabularies.STYLES for s in t["styles"]]
    assert code == 0 and all(f"`{slug}`" in brief for slug in slugs)
    assert '"blank": {"mounts": "fixed"}' in brief


@pytest.mark.parametrize("argv,problem", [
    (["--products"], "--products goes with"),
    (["--products", "--list", "1", "--quick"], "--quick can't go with"),
    (["--products", "--unsure", "--brief"], "--unsure goes with"),
    (["--unsure", "--list", "1"], "--unsure goes with"),
])
def test_flags_that_dont_go_together(capsys, argv, problem):
    code, out = cli(capsys, *argv)
    assert code == 1 and problem in out
