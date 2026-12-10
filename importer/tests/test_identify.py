"""identify: writing Claude's answers, listing work, and the brief."""

import json
import os

import pytest

import identify
import process_library as pl
from conftest import make_row, read_library


def run_cli(*argv):
    return pl.main(["identify", *argv])


def cli(capsys, *argv):
    with pytest.raises(SystemExit) as exit_:
        run_cli(*argv)
    return exit_.value.code, capsys.readouterr().out


# --------------------------------------------------------------------------- #
# apply_answer (pure)
# --------------------------------------------------------------------------- #

def test_overwrites_sets_guessed_and_rederives():
    row = make_row("x1", "a.pdf", "new", ProductType="film-cameras", Manufacturer="Pentax",
                   Model="6x7", DocType="repair-manual")
    pl.derive_row(row)
    changes = identify.apply_answer(row, {"Model": "67II", "DocType": "service-manual"})
    assert row["State"] == "guessed"
    assert row["Model"] == "67II"
    assert row["Title"] == "Pentax 67II Service Manual"
    assert "67ii" in row["OutputPath"]
    assert changes["Model"] == ("6x7", "67II")
    assert changes["State"] == ("new", "guessed")


def test_blank_never_clears():
    row = make_row("x1", "a.pdf", "new", Model="F3")
    identify.apply_answer(row, {"Model": "", "Manufacturer": "Nikon"})
    assert row["Model"] == "F3"
    assert row["Manufacturer"] == "Nikon"


def test_guessed_rows_can_be_reidentified():
    row = make_row("x1", "a.pdf", "guessed", Model="F3")
    identify.apply_answer(row, {"Model": "F3HP"})
    assert row["Model"] == "F3HP"


@pytest.mark.parametrize("state", ["ready", "processed", "error", "out-of-scope", "duplicate"])
def test_refuses_reviewed_rows(state):
    row = make_row("x1", "a.pdf", state, Model="F3")
    with pytest.raises(identify.IdentifyError):
        identify.apply_answer(row, {"Model": "F4"})
    assert row["Model"] == "F3"


def test_issue_date_normalised():
    row = make_row("x1", "a.pdf", "new", DocType="issue", Series="camera-craftsman")
    identify.apply_answer(row, {"IssueDate": "November-December 1957"})
    assert row["IssueDate"] == "1957-1112"


def test_note_replaces_claude_segment_and_keeps_others():
    notes = "dup: s3/copy.pdf | claude: old note | content-dup of abc | my own note"
    out = identify.with_note(notes, "new note")
    assert out == "dup: s3/copy.pdf | content-dup of abc | my own note | claude: new note"
    assert identify.with_note(out, "") == "dup: s3/copy.pdf | content-dup of abc | my own note"
    assert identify.with_note("", "first") == "claude: first"


def test_parse_assignments():
    assert identify.parse_assignments(["Model=EOS 1N RS", "Products=(A, B=c, lenses)"]) == {
        "Model": "EOS 1N RS", "Products": "(A, B=c, lenses)"}
    with pytest.raises(identify.IdentifyError, match="can.t set Title"):
        identify.parse_assignments(["Title=Nope"])
    with pytest.raises(identify.IdentifyError, match="COLUMN=VALUE"):
        identify.parse_assignments(["Model"])


def test_vocabulary_warnings():
    assert identify.vocabulary_warnings(
        {"DocType": "service-manual", "ProductType": "lenses", "Manufacturer": "Nikon"}) == []
    w = identify.vocabulary_warnings({"DocType": "brochure", "ProductType": "cine",
                                      "Source": "maybe", "Manufacturer": "Sunpak",
                                      "IssueDate": "soon"})
    assert len(w) == 5


def test_every_doctype_has_a_hint():
    assert {slug for slug, *_ in pl.DOC_TYPES} <= set(identify.DOC_TYPE_HINTS)
    assert set(pl.SERIES) <= set(identify.SERIES_HINTS)


# --------------------------------------------------------------------------- #
# The command, end to end on a tmp library
# --------------------------------------------------------------------------- #

def test_set_writes_row(library, capsys):
    code, out = cli(capsys, "aaa000000002", "--set", "Model=67II", "DocType=service-manual",
                    "--note", "low confidence: Source")
    assert code == 0
    assert "'6x7' -> '67II'" in out
    row = read_library()["aaa000000002"]
    assert (row["State"], row["Model"], row["DocType"]) == ("guessed", "67II", "service-manual")
    assert row["Title"] == "Pentax 67II Service Manual"
    assert row["Notes"] == "dup: s3/copy.pdf | claude: low confidence: Source"


def test_set_on_ready_row_refused_and_unchanged(library, capsys):
    before = read_library()["aaa000000006"]
    code, out = cli(capsys, "aaa000000006", "--set", "Model=M2")
    assert code == 1 and "identify only touches" in out
    assert read_library()["aaa000000006"] == before


def test_later_rows_are_left_for_you(library, capsys):
    store = pl.LibraryStore(pl.LIBRARY_PATH, pl.COLUMNS)
    rows = store.load()
    next(r for r in rows if r["FileID"] == "aaa000000001")["State"] = "later"
    store.save(rows)
    listed = [i["FileID"] for i in json.loads(cli(capsys, "--list", "100")[1])]
    assert "aaa000000001" not in listed
    code, out = cli(capsys, "aaa000000001", "--set", "Model=F3HP")
    assert code == 1 and "identify only touches" in out


def test_set_unknown_row_or_column_fails(library, capsys):
    assert cli(capsys, "nope", "--set", "Model=x")[0] == 1
    assert cli(capsys, "aaa000000001", "--set", "Title=x")[0] == 1


def test_unknown_vocabulary_warns_but_writes(library, capsys):
    code, out = cli(capsys, "aaa000000001", "--set", "DocType=brochure")
    assert code == 0 and "warning: DocType 'brochure'" in out
    assert read_library()["aaa000000001"]["DocType"] == "brochure"


def test_list_returns_new_rows_only_with_backup(library, capsys):
    code, out = cli(capsys, "--list", "2")
    assert code == 0
    items = json.loads(out)
    assert len(items) == 2
    states = {r["FileID"]: r["State"] for r in read_library().values()}
    assert all(states[i["FileID"]] == "new" for i in items)
    assert items[0]["path"].startswith(pl.INCOMING)
    assert set(items[0]["current"]) == set(identify.SETTABLE)
    backups = os.listdir(pl.BACKUP_DIR)
    assert len(backups) == 1 and backups[0].endswith("-pre-identify.json")


def test_list_all_and_only_filter(library, capsys):
    items = json.loads(cli(capsys, "--list", "100")[1])
    assert len(items) == 3                                     # the three new rows
    items = json.loads(cli(capsys, "--list", "100", "--only", "craftsman")[1])
    assert [i["FileID"] for i in items] == ["aaa000000009"]


def test_list_product_type_filter(library, capsys):
    items = json.loads(cli(capsys, "--list", "100", "--product-type", "film-cameras")[1])
    assert [i["FileID"] for i in items] == ["aaa000000001", "aaa000000002"]   # new only
    items = json.loads(cli(capsys, "--list", "100", "--product-type", "film-cameras",
                           "--only", "pentax")[1])
    assert [i["FileID"] for i in items] == ["aaa000000002"]
    assert json.loads(cli(capsys, "--list", "100", "--product-type", "lenses")[1]) == []


def test_list_exclude_filters_on_the_filename(library, capsys):
    items = json.loads(cli(capsys, "--list", "100", "--exclude", "PENTAX")[1])
    assert "aaa000000002" not in [i["FileID"] for i in items] and len(items) == 2
    # Only the filename counts, not the folders above it.
    items = json.loads(cli(capsys, "--list", "100", "--exclude", "s3")[1])
    assert len(items) == 3


def test_list_no_duplicates_leaves_out_suspects(library, capsys):
    store = pl.LibraryStore(pl.LIBRARY_PATH, pl.COLUMNS)
    rows = store.load()
    next(r for r in rows if r["FileID"] == "aaa000000001")["DuplicateOf"] = "aaa000000006"
    store.save(rows)
    listed = [i["FileID"] for i in json.loads(cli(capsys, "--list", "100", "--no-duplicates")[1])]
    assert "aaa000000001" not in listed and len(listed) == 2


def test_list_rejects_unknown_product_type(library, capsys):
    code, _ = cli(capsys, "--list", "5", "--product-type", "camera")   # argparse refuses
    assert code == 2 and not os.path.exists(pl.BACKUP_DIR)


def test_list_with_nothing_to_do_takes_no_backup(library, capsys):
    json.loads(cli(capsys, "--list", "5", "--only", "zzz")[1])
    assert not os.path.exists(pl.BACKUP_DIR)


def test_brief_covers_the_vocabularies(library, capsys):
    code, brief = cli(capsys, "--brief")
    assert code == 0
    for slug, *_ in pl.DOC_TYPES:
        assert f"`{slug}`" in brief
    for pt in pl.PRODUCT_TYPES:
        assert f"`{pt}`" in brief
    assert "identify <FileID>" in brief
    assert "Leica-M3-Service.pdf" in brief                    # a reviewed example


def test_concurrent_set_calls_all_persist(library):
    """Parallel agents each writing one row via the CLI."""
    import subprocess
    import sys
    import textwrap
    ids = ["aaa000000001", "aaa000000002", "aaa000000009"]
    script = textwrap.dedent(f"""
        import sys; sys.path.insert(0, {os.path.dirname(os.path.dirname(os.path.abspath(__file__)))!r})
        import process_library as pl
        pl.LIBRARY_PATH = {pl.LIBRARY_PATH!r}
        pl.BACKUP_DIR = {pl.BACKUP_DIR!r}
        pl.main(["identify", sys.argv[1], "--set", "Model=M-" + sys.argv[1]])
    """)
    procs = [subprocess.Popen([sys.executable, "-c", script, i]) for i in ids]
    assert [p.wait(60) for p in procs] == [0, 0, 0]
    rows = read_library()
    for i in ids:
        assert rows[i]["Model"] == f"M-{i}" and rows[i]["State"] == "guessed"


def test_author_override_can_be_set(library):
    identify.set_answer("aaa000000001", {"DocType": "repair-guide", "Source": "third-party",
                                         "AuthorOverride": "Mel Parker Jones"})
    row = read_library()["aaa000000001"]
    assert (row["AuthorOverride"], row["Author"]) == ("Mel Parker Jones", "Mel Parker Jones")


def test_brief_explains_author_override(library):
    assert "AuthorOverride" in identify.build_brief(pl.load_library())


def test_title_and_description_overrides_can_be_set(library):
    identify.set_answer("aaa000000001", {"TitleOverride": "Leica M3 Manual (German)",
                                         "DescriptionOverride": "German edition"})
    row = read_library()["aaa000000001"]
    assert (row["Title"], row["Description"]) == ("Leica M3 Manual (German)", "German edition")


def test_brief_explains_title_override(library):
    brief = identify.build_brief(pl.load_library())
    assert "TitleOverride" in brief and "DescriptionOverride" in brief


def test_brief_sends_owners_manuals_to_out_of_scope(library):
    brief = identify.build_brief(pl.load_library())
    assert "suggests out-of-scope: owner's manual" in brief
    assert "suggests error: unreadable" in brief


# --------------------------------------------------------------------------- #
# --quick: filename-only answers (/quick-identify)
# --------------------------------------------------------------------------- #

def test_quick_answer_keeps_row_new_and_marks_note():
    row = make_row("x1", "Nikon/Nikon F4 - repair manual.pdf", "new", Notes="dup: a.pdf")
    changes = identify.apply_answer(row, {"Manufacturer": "Nikon", "Model": "F4"},
                                    "low confidence: DocType", quick=True)
    assert row["State"] == "new" and "State" not in changes
    assert row["Title"].startswith("Nikon F4")                  # still re-derived
    assert row["Notes"] == "dup: a.pdf | claude: from filename: low confidence: DocType"
    assert identify.is_quick_answered(row)


def test_quick_answer_without_note_still_marked():
    row = make_row("x1", "a.pdf", "new")
    identify.apply_answer(row, {}, quick=True)
    assert row["Notes"] == "claude: from filename" and identify.is_quick_answered(row)


def test_quick_never_touches_guessed_rows():
    row = make_row("x1", "a.pdf", "guessed", Model="F3HP")
    with pytest.raises(identify.IdentifyError, match="--quick"):
        identify.apply_answer(row, {"Model": "F3"}, quick=True)
    assert row["Model"] == "F3HP"


def test_full_identify_replaces_quick_note():
    row = make_row("x1", "a.pdf", "new")
    identify.apply_answer(row, {"Model": "F3"}, quick=True)
    identify.apply_answer(row, {"Model": "F3HP"}, "read it")
    assert (row["State"], row["Notes"]) == ("guessed", "claude: read it")


def test_full_identify_without_a_note_drops_the_quick_marker():
    row = make_row("x1", "a.pdf", "new", Notes="dup: a.pdf")
    identify.apply_answer(row, {"Model": "F3"}, "unsure", quick=True)
    identify.apply_answer(row, {"Model": "F3HP"})
    assert (row["State"], row["Notes"]) == ("guessed", "dup: a.pdf")


def test_quick_list_gives_names_only_and_skips_answered(library, capsys):
    items = json.loads(cli(capsys, "--list", "100", "--quick")[1])
    assert len(items) == 3                                     # the three new rows
    assert set(items[0]) == {"FileID", "RawPath", "current"}
    assert all(v for i in items for v in i["current"].values())   # blanks left out
    assert os.listdir(pl.BACKUP_DIR)[0].endswith("-pre-quick-identify.json")
    identify.set_answer("aaa000000001", {"Model": "F3"}, quick=True)
    listed = [i["FileID"] for i in json.loads(cli(capsys, "--list", "100", "--quick")[1])]
    assert "aaa000000001" not in listed and len(listed) == 2
    # the full /identify still lists it: it's still new
    assert "aaa000000001" in [i["FileID"] for i in json.loads(cli(capsys, "--list", "100")[1])]


def test_quick_set_via_cli(library, capsys):
    code, out = cli(capsys, "aaa000000002", "--quick", "--set", "Model=67II")
    assert code == 0
    row = read_library()["aaa000000002"]
    assert (row["State"], row["Model"]) == ("new", "67II")
    assert row["Notes"] == "dup: s3/copy.pdf | claude: from filename"


def test_answers_file_applies_many_in_one_save(library, capsys, tmp_path):
    answers = tmp_path / "answers.json"
    answers.write_text(json.dumps([
        {"FileID": "aaa000000001", "set": {"Model": "F3HP", "DocType": "brochure"},
         "note": "suggests out-of-scope: brochure"},
        {"FileID": "aaa000000002", "set": {}},
        {"FileID": "aaa000000003", "set": {"Model": "ZZ-9"}},      # guessed: skipped
        {"FileID": "nope", "set": {"Model": "x"}},
    ]))
    code, out = cli(capsys, "--quick", "--answers", str(answers))
    assert code == 0
    assert "2 saved, 2 skipped" in out
    assert "warning: aaa000000001: DocType 'brochure'" in out
    rows = read_library()
    assert (rows["aaa000000001"]["State"], rows["aaa000000001"]["Model"]) == ("new", "F3HP")
    assert rows["aaa000000001"]["Notes"].endswith(
        "claude: from filename: suggests out-of-scope: brochure")
    assert identify.is_quick_answered(rows["aaa000000002"])
    assert rows["aaa000000003"]["Model"] != "ZZ-9"


def test_answers_without_quick_set_guessed(library, capsys, tmp_path):
    answers = tmp_path / "answers.json"
    answers.write_text(json.dumps([{"FileID": "aaa000000001", "set": {"Model": "F3HP"},
                                    "note": "read"}]))
    assert cli(capsys, "--answers", str(answers))[0] == 0
    row = read_library()["aaa000000001"]
    assert (row["State"], row["Notes"]) == ("guessed", "claude: read")


@pytest.mark.parametrize("content", ['{"FileID": "x"}', '[{"set": {}}]',
                                     '[{"FileID": "aaa000000001", "set": {"Title": "x"}}]',
                                     'not json'])
def test_bad_answers_file_writes_nothing(library, capsys, tmp_path, content):
    before = read_library()
    answers = tmp_path / "answers.json"
    answers.write_text(content)
    assert cli(capsys, "--quick", "--answers", str(answers))[0] == 1
    assert read_library() == before


def test_quick_brief_is_filename_only(library, capsys):
    code, brief = cli(capsys, "--brief", "--quick")
    assert code == 0
    assert "from its path alone" in brief and "--quick --answers" in brief
    assert "pdftoppm" not in brief
    for slug, *_ in pl.DOC_TYPES:
        assert f"`{slug}`" in brief
    assert "Leica-M3-Service.pdf" in brief
    assert "{" not in brief.split("## Writing your answers")[1].split("```")[0]


def test_answers_null_is_blank_not_text(library, capsys, tmp_path):
    answers = tmp_path / "answers.json"
    answers.write_text(json.dumps([{"FileID": "aaa000000001",
                                    "set": {"ProductType": None, "Model": "F3HP"}}]))
    assert cli(capsys, "--quick", "--answers", str(answers))[0] == 0
    row = read_library()["aaa000000001"]
    assert (row["ProductType"], row["Model"]) == ("film-cameras", "F3HP")


def test_a_make_with_no_record_is_warned_about_but_a_lens_maker_is_not():
    # Sigma has a make record but no models identified from filenames (lenses are left out)
    assert identify.vocabulary_warnings({"Manufacturer": "Sigma"}) == []
    assert identify.vocabulary_warnings({"Manufacturer": "Nikon"}) == []
    assert identify.vocabulary_warnings({"Manufacturer": "Acme"}) == [
        "Manufacturer 'Acme' has no make record in data/makes/ (new make?)"]


def test_product_warnings_point_at_ids_and_proposals(tmp_path, monkeypatch):
    from pipeline import site_records as sr
    (tmp_path / "data/makes").mkdir(parents=True)
    (tmp_path / "data/makes/nikon.md").write_text("---\nname: Nikon\n---\n")
    (tmp_path / "data/products/nikon").mkdir(parents=True)
    (tmp_path / "data/products/nikon/f2.md").write_text(
        "---\nmodel: F2\nproductType: film-cameras\n---\n")
    monkeypatch.setitem(sr._REGISTRY, "default", sr.Registry(str(tmp_path)))
    assert identify.product_warnings(
        {"Products": "nikon/f2, (Nikon, F3HP, film-cameras)"}) == []
    w = identify.product_warnings({"Products": "nikon/f3, (Nikon, F-2, film-cameras)",
                                   "RelatedProducts": "(Nikon, F9), Nikon F4"})
    assert w == [
        "Products: nikon/f3 has no record in data/products/: write it as "
        "(Make, Model, product-type)",
        "Products: (Nikon, F-2, film-cameras) has a record: write its id, nikon/f2",
        "RelatedProducts: (Nikon, F9, ) should be (Make, Model, product-type)",
        "RelatedProducts: Nikon F4 isn't a product id or (Make, Model, type)",
    ]
