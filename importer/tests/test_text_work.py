"""text_work: preparing title and description rewriting, and the factory formula."""

import json
import os

import pytest

import process_library as pl
import text_work
from conftest import make_row, read_library


def manual(**fields):
    fields.setdefault("DocType", "service-manual")
    row = make_row("m1", "s3/nikon-f2.pdf", "guessed", Manufacturer="Nikon", Model="F2",
                   **fields)
    pl.derive_row(row)
    return row


# --------------------------------------------------------------------------- #
# The factory formula
# --------------------------------------------------------------------------- #

def test_a_makers_manual_gets_the_formula():
    assert text_work.factory_description(manual()) == \
        "The original factory service manual from Nikon covering the F2 camera."


def covering(products):
    row = manual(Products=products)
    pl.derive_row(row)
    return text_work.factory_description(row).split(" covering the ")[1]


def test_the_formula_names_every_model_covered_and_other_makes():
    assert covering("(Nikon, F2, film-cameras), (Nikon, F2AS, film-cameras), "
                    "(Kalimar, Reflex, film-cameras)") == "F2, F2AS and Kalimar Reflex cameras."


@pytest.mark.parametrize("products, phrase", [
    ("(Sony, 20mm f/2.8, lenses)", "20mm f/2.8 lens."),
    ("(Sony, 20mm f/2.8, lenses), (Sony, 28mm f/2.8, lenses)", "20mm f/2.8 and 28mm f/2.8 lenses."),
    ("(Nikon, SB-800, flashes), (Nikon, SB-600, flashes)", "SB-800 and SB-600 flashes."),
    ("(Nikon, F2, film-cameras), (Nikon, 50mm f/1.4, lenses)", "F2 camera and the 50mm f/1.4 lens."),
    ("(Nikon, F2, film-cameras), (Nikon, F3, film-cameras), (Nikon, DE-1, camera-accessories)",
     "F2 and F3 cameras and the DE-1."),
    ("(Prontor, Synchro Compur Shutter, shutters)", "Synchro Compur Shutter."),
    ("(Wollensak, Rapax Shutters, shutters), (Wollensak, Alphax, shutters)",
     "Rapax Shutters and the Alphax shutter."),
    ("(Gossen, Lunasix 3, meters)", "Lunasix 3 meter."),
])
def test_the_formula_names_what_each_product_is(products, phrase):
    assert covering(products) == phrase


def test_a_long_list_of_models_is_summed_up():
    models = ", ".join(f"(Nikon, F{i}, film-cameras)" for i in range(1, 12))
    assert covering(models).endswith("F6, F7 and 4 other cameras.")
    mixed = models + ", (Nikon, 50mm f/1.4, lenses)"
    assert covering(mixed).endswith("F7 and 5 other models.")


def test_the_formula_gives_the_languages_a_title_names():
    row = manual(TitleOverride="Nikon F2 Service Manual (German, English, French)")
    pl.derive_row(row)
    assert text_work.factory_description(row).endswith(
        "covering the F2 camera, in German, English and French.")
    row = manual(TitleOverride="Nikon F2 Service Manual (English)")
    pl.derive_row(row)
    assert text_work.factory_description(row).endswith("covering the F2 camera.")


@pytest.mark.parametrize("fields", [
    {"AuthorOverride": "National Camera"},        # someone else's manual
    {"DocType": "repair-guide"},                   # a guide, and no author written in
    {"DocType": "article", "AuthorOverride": "Nikon"},  # not an official kind
    {"Source": "third-party"},                     # found to be someone else's
])
def test_no_formula_for_other_documents(fields):
    assert text_work.factory_description(manual(**fields)) == ""


def test_a_published_guide_goes_by_its_stored_author():
    row = manual(DocType="repair-guide")
    row.update(State="processed", Author="Nikon")
    assert text_work.factory_description(row).startswith("The original factory repair guide")
    row = manual()
    row.update(State="processed", Author="Rick Oleson")
    assert text_work.factory_description(row) == ""


def test_a_repair_guide_the_maker_wrote_gets_the_formula():
    row = manual(DocType="repair-guide", AuthorOverride="Nikon")
    assert text_work.factory_description(row) == \
        "The original factory repair guide from Nikon covering the F2 camera."


@pytest.mark.parametrize("doc_type, kind", [("parts-list", "parts list"),
                                             ("exploded-diagram", "exploded diagram"),
                                             ("service-bulletin", "service bulletin"),
                                             ("adjustment-guide", "adjustment guide"),
                                             ("wiring-diagram", "wiring diagram")])
def test_a_makers_parts_list_or_exploded_diagram_gets_it_too(doc_type, kind):
    assert text_work.factory_description(manual(DocType=doc_type)) == \
        f"The original factory {kind} from Nikon covering the F2 camera."


def test_title_languages_only_reads_language_lists():
    assert text_work.title_languages("X (German, English)") == ["German", "English"]
    assert text_work.title_languages("X (Canon)") == []
    assert text_work.title_languages("X Part 2 of 4") == []


# --------------------------------------------------------------------------- #
# Which rows, and reading a PDF
# --------------------------------------------------------------------------- #

def test_text_rows_leaves_out_issues_written_descriptions_and_other_states():
    rows = [
        make_row("a", "a.pdf", "processed", DocType="service-manual"),
        make_row("b", "b.pdf", "guessed", DocType="parts-list"),
        make_row("c", "c.pdf", "processed", DocType="issue"),
        make_row("d", "d.pdf", "processed", DocType="guide",
                 DescriptionOverride="A long written description of this guide that runs "
                                     "to well over twelve words in all"),
        make_row("e", "e.pdf", "new", DocType="guide"),
    ]
    assert [r["FileID"] for r in text_work.text_rows(rows)] == ["a", "b"]
    assert [r["FileID"] for r in text_work.text_rows(rows, include_written=True)] == ["a", "b", "d"]
    assert [r["FileID"] for r in text_work.text_rows(rows, state="guessed")] == ["b"]
    assert [r["FileID"] for r in text_work.text_rows(rows, ids=["b", "c"])] == ["b"]
    assert [r["FileID"] for r in text_work.text_rows(rows, limit=1)] == ["a"]


def test_sample_pages_spread_through_the_document():
    assert text_work.sample_pages(2) == []
    assert text_work.sample_pages(40) == [10, 20, 30]
    assert text_work.sample_pages(4) == [3]


def test_usable_text_needs_enough_words_of_letters():
    assert text_work.usable_text("word " * 200)
    assert not text_work.usable_text("word " * 20)
    assert not text_work.usable_text("12 34 56 " * 100)


# --------------------------------------------------------------------------- #
# identify --text --prepare
# --------------------------------------------------------------------------- #

def prepare_run(capsys, out, *extra):
    with pytest.raises(SystemExit) as exit_:
        pl.main(["identify", "--text", "--prepare", str(out), *extra])
    return exit_.value.code, capsys.readouterr().out


def test_prepare_grids_the_covers_that_may_be_official_and_batches_the_rest(library, capsys,
                                                                            tmp_path):
    out = tmp_path / "run"
    code, printed = prepare_run(capsys, out)
    assert code == 0
    # The Canon AE-1 service manual (guessed), the Olympus repair manual and the
    # Retina parts list (processed) may be their makers'; the Minolta guide goes to an agent
    covers = json.loads((out / "covers-01.json").read_text())
    assert [c["FileID"] for c in covers] == ["aaa000000003", "aaa000000005", "aaa000000007"]
    assert covers[0]["DocType"] == "service-manual" and covers[0]["OnGrid"] is False  # no PDF
    assert not (out / "factory-answers.json").exists()
    batch = json.loads((out / "batch-01.json").read_text())
    assert [i["FileID"] for i in batch] == ["aaa000000004"]
    assert batch[0]["Products"] == ["Minolta X-700"] and batch[0]["Missing"] is True
    assert "prepared 4 rows" in printed and "3 that may be their maker's own" in printed


def test_verdicts_give_the_formula_mark_third_party_and_batch_the_rest(library, capsys,
                                                                       tmp_path):
    out = tmp_path / "run"
    prepare_run(capsys, out)
    (out / "verdicts-01.json").write_text(json.dumps([
        {"FileID": "aaa000000003", "official": "yes"},
        {"FileID": "aaa000000005", "official": "no", "note": "a repair school's manual"},
        {"FileID": "aaa000000007", "official": "unsure", "note": "no cover"},
    ]))
    code, printed = prepare_run(capsys, out, "--verdicts")
    assert code == 0
    assert "1 official" in printed and "1 third-party" in printed and "1 unsure" in printed
    factory = json.loads((out / "factory-answers.json").read_text())
    assert factory == [{"FileID": "aaa000000003", "note": "factory formula", "set": {
        "DescriptionOverride": "The original factory service manual from Canon covering the AE-1 camera."}}]
    assert json.loads((out / "source-answers.json").read_text()) == [{
        "FileID": "aaa000000005", "set": {"Source": "third-party"},
        "note": "a repair school's manual"}]
    # numbered after the first pass's batch
    recheck = json.loads((out / "batch-02.json").read_text())
    assert [(i["FileID"], i["CoverCheck"]["official"]) for i in recheck] == [
        ("aaa000000005", "no"), ("aaa000000007", "unsure")]


def test_a_verdict_must_be_yes_no_or_unsure(library, capsys, tmp_path):
    out = tmp_path / "run"
    prepare_run(capsys, out)
    (out / "verdicts-01.json").write_text(json.dumps([{"FileID": "aaa000000003",
                                                       "official": "maybe"}]))
    code, printed = prepare_run(capsys, out, "--verdicts")
    assert code == 1 and "must be one of yes, no, unsure" in printed


def test_a_source_answer_marks_a_manual_third_party_and_drops_the_maker_as_author(
        library, capsys, tmp_path):
    path = tmp_path / "source.json"
    path.write_text(json.dumps([{"FileID": "aaa000000005", "set": {"Source": "third-party"}}]))
    with pytest.raises(SystemExit) as exit_:
        pl.main(["identify", "--answers", str(path), "--text"])
    assert exit_.value.code == 0
    row = read_library()["aaa000000005"]
    assert (row["Source"], row["Author"]) == ("third-party", "")
    path.write_text(json.dumps([{"FileID": "aaa000000005", "set": {"Source": "someone"}}]))
    with pytest.raises(SystemExit) as exit_:
        pl.main(["identify", "--answers", str(path), "--text"])
    assert "skipped aaa000000005" in capsys.readouterr().out


def test_prepare_takes_a_list_of_ids(library, capsys, tmp_path):
    ids = tmp_path / "ids.json"
    ids.write_text(json.dumps(["aaa000000007"]))
    with pytest.raises(SystemExit):
        pl.main(["identify", "--text", "--prepare", str(tmp_path / "run"), "--ids", str(ids)])
    assert "prepared 1 rows" in capsys.readouterr().out


def test_prepare_needs_text(library, capsys, tmp_path):
    with pytest.raises(SystemExit) as exit_:
        pl.main(["identify", "--prepare", str(tmp_path / "run")])
    assert exit_.value.code == 1 and "goes with --text" in capsys.readouterr().out


# --------------------------------------------------------------------------- #
# --rename
# --------------------------------------------------------------------------- #

def test_rename_lets_an_unpublished_rows_file_take_its_new_title(library, capsys, tmp_path):
    path = tmp_path / "text.json"
    path.write_text(json.dumps([{"FileID": "aaa000000003",
                                 "set": {"TitleOverride": "Canon AE-1 Service Manual Part 1"}}]))
    with pytest.raises(SystemExit) as exit_:
        pl.main(["identify", "--answers", str(path), "--text", "--rename"])
    assert exit_.value.code == 0
    row = read_library()["aaa000000003"]
    assert row["NewFilename"] == ""
    assert os.path.basename(pl.build_output_path(row)) == "canon-ae-1-service-manual-part-1.pdf"


def test_rename_goes_with_answers(library, capsys):
    with pytest.raises(SystemExit) as exit_:
        pl.main(["identify", "--rename"])
    assert exit_.value.code == 1 and "go with --answers" in capsys.readouterr().out


def test_render_caps_an_outsized_page(tmp_path):
    """A fold-out drawing comes out no bigger than an ordinary page."""
    import shutil
    import pikepdf
    from PIL import Image
    if not shutil.which("pdftoppm"):
        pytest.skip("pdftoppm not installed")
    pdf = pikepdf.new()
    pdf.add_blank_page(page_size=(2384, 3370))  # A0, in points
    src = tmp_path / "big.pdf"
    pdf.save(src)
    out = tmp_path / "big.png"
    assert text_work.render(str(src), 1, str(out), longest=330)
    assert max(Image.open(out).size) == 330
