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
    row = make_row("x1", "a.pdf", "new", Manufacturer="Pentax", Model="6x7",
                   DocType="repair-manual")
    pl.derive_row(row)
    changes = identify.apply_answer(row, {"Products": "(Pentax, 67II, film-cameras)", "DocType": "service-manual"})
    assert row["State"] == "guessed"
    assert row["Products"] == "(Pentax, 67II, film-cameras)"
    assert row["Title"] == "Pentax 67II Service Manual"
    assert "67ii" in row["OutputPath"]
    assert changes["Products"] == ("(Pentax, 6x7, film-cameras)", "(Pentax, 67II, film-cameras)")
    assert changes["State"] == ("new", "guessed")


def test_blank_never_clears():
    row = make_row("x1", "a.pdf", "new", Products="nikon/f3")
    identify.apply_answer(row, {"Products": "", "Source": "official"})
    assert row["Products"] == "nikon/f3"
    assert row["Source"] == "official"


def test_guessed_rows_can_be_reidentified():
    row = make_row("x1", "a.pdf", "guessed", Products="nikon/f3")
    identify.apply_answer(row, {"Products": "nikon/f3hp"})
    assert row["Products"] == "nikon/f3hp"


@pytest.mark.parametrize("state", ["ready", "processed", "error", "out-of-scope", "duplicate"])
def test_refuses_reviewed_rows(state):
    row = make_row("x1", "a.pdf", state, Products="nikon/f3")
    with pytest.raises(identify.IdentifyError):
        identify.apply_answer(row, {"Products": "nikon/f4"})
    assert row["Products"] == "nikon/f3"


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


def test_with_note_keeps_your_note_on_the_line_after_claudes():
    notes = "claude: factory formula\nTODO: Check extra pages | not-dup: abc"
    assert identify.with_note(notes, "corrections list first") == \
        "TODO: Check extra pages | not-dup: abc | claude: corrections list first"


def test_parse_assignments():
    assert identify.parse_assignments(["DocType=parts-list", "Products=(A, B=c, lenses)"]) == {
        "DocType": "parts-list", "Products": "(A, B=c, lenses)"}
    with pytest.raises(identify.IdentifyError, match="can.t set Title"):
        identify.parse_assignments(["Title=Nope"])
    with pytest.raises(identify.IdentifyError, match="can.t set Model"):
        identify.parse_assignments(["Model=F3"])
    with pytest.raises(identify.IdentifyError, match="COLUMN=VALUE"):
        identify.parse_assignments(["Products"])


def test_vocabulary_warnings():
    assert identify.vocabulary_warnings({"DocType": "service-manual", "Source": "official"}) == []
    w = identify.vocabulary_warnings({"DocType": "brochure", "Source": "maybe",
                                      "IssueDate": "soon"})
    assert len(w) == 3


def test_every_doctype_has_a_hint():
    assert {slug for slug, *_ in pl.DOC_TYPES} <= set(identify.DOC_TYPE_HINTS)
    assert set(pl.SERIES) <= set(identify.SERIES_HINTS)


# --------------------------------------------------------------------------- #
# The command, end to end on a tmp library
# --------------------------------------------------------------------------- #

def test_set_writes_row(library, capsys):
    code, out = cli(capsys, "aaa000000002", "--set", "Products=(Pentax, 67II, film-cameras)",
                    "DocType=service-manual", "--note", "low confidence: Source")
    assert code == 0
    assert "'(Pentax, 6x7, film-cameras)' -> '(Pentax, 67II, film-cameras)'" in out
    row = read_library()["aaa000000002"]
    assert (row["State"], row["Products"], row["DocType"]) == ("guessed", "(Pentax, 67II, film-cameras)",
                                                               "service-manual")
    assert row["Title"] == "Pentax 67II Service Manual"
    assert row["Notes"] == "dup: s3/copy.pdf | claude: low confidence: Source"


def test_set_on_ready_row_refused_and_unchanged(library, capsys):
    before = read_library()["aaa000000006"]
    code, out = cli(capsys, "aaa000000006", "--set", "Products=(Leica, M2, film-cameras)")
    assert code == 1 and "identify only touches" in out
    assert read_library()["aaa000000006"] == before


def test_later_rows_are_listed_only_when_asked_for(library, capsys):
    store = pl.LibraryStore(pl.LIBRARY_PATH, pl.COLUMNS)
    rows = store.load()
    next(r for r in rows if r["FileID"] == "aaa000000001")["State"] = "later"
    store.save(rows)
    listed = [i["FileID"] for i in json.loads(cli(capsys, "--list", "100")[1])]
    assert "aaa000000001" not in listed
    listed = [i["FileID"] for i in json.loads(cli(capsys, "--list", "100", "--state", "later")[1])]
    assert listed == ["aaa000000001"]


def test_identifying_a_later_row_makes_it_guessed(library, capsys):
    store = pl.LibraryStore(pl.LIBRARY_PATH, pl.COLUMNS)
    rows = store.load()
    next(r for r in rows if r["FileID"] == "aaa000000001")["State"] = "later"
    store.save(rows)
    code, _ = cli(capsys, "aaa000000001", "--set", "Products=(Nikon, F3HP, film-cameras)")
    row = read_library()["aaa000000001"]
    assert code == 0
    assert (row["State"], row["Products"]) == ("guessed", "(Nikon, F3HP, film-cameras)")


def test_set_unknown_row_or_column_fails(library, capsys):
    assert cli(capsys, "nope", "--set", "DocType=guide")[0] == 1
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


def test_list_guessed_rows_to_identify_again(library, capsys):
    items = json.loads(cli(capsys, "--list", "100", "--state", "guessed")[1])
    assert [i["FileID"] for i in items] == ["aaa000000003", "aaa000000004", "aaa000000005"]
    assert cli(capsys, "--list", "100", "--state", "guessed", "--quick")[0] == 1
    assert cli(capsys, "--list", "100", "--state", "ready")[0] == 2      # argparse refuses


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
        pl.main(["identify", sys.argv[1], "--set", "Products=(Acme, M-" + sys.argv[1] + ", film-cameras)"])
    """)
    procs = [subprocess.Popen([sys.executable, "-c", script, i]) for i in ids]
    assert [p.wait(60) for p in procs] == [0, 0, 0]
    rows = read_library()
    for i in ids:
        assert rows[i]["Products"] == f"(Acme, M-{i}, film-cameras)" and rows[i]["State"] == "guessed"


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


def test_brief_explains_library_documents(library):
    brief = identify.build_brief(pl.load_library())
    assert "goes in the site's\n    Library" in brief and "`library: <why>`" in brief
    assert "`book` (Book)" in brief and "`reference` (Reference)" in brief
    quick = identify.build_brief(pl.load_library(), quick=True)
    assert "`library?`" in quick and "Library: leave Products empty" not in quick


def test_brief_sends_owners_manuals_to_out_of_scope(library):
    brief = identify.build_brief(pl.load_library())
    assert "suggests out-of-scope: owner's manual" in brief
    assert "suggests error: unreadable" in brief


# --------------------------------------------------------------------------- #
# --quick: filename-only answers (/quick-identify)
# --------------------------------------------------------------------------- #

def test_quick_answer_keeps_row_new_and_marks_note():
    row = make_row("x1", "Nikon/Nikon F4 - repair manual.pdf", "new", Notes="dup: a.pdf")
    changes = identify.apply_answer(row, {"Products": "(Nikon, F4, film-cameras)"},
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
    row = make_row("x1", "a.pdf", "guessed", Products="(Nikon, F3HP, film-cameras)")
    with pytest.raises(identify.IdentifyError, match="--quick"):
        identify.apply_answer(row, {"Products": "(Nikon, F3, film-cameras)"}, quick=True)
    assert row["Products"] == "(Nikon, F3HP, film-cameras)"


def test_full_identify_replaces_quick_note():
    row = make_row("x1", "a.pdf", "new")
    identify.apply_answer(row, {"Products": "(Nikon, F3, film-cameras)"}, quick=True)
    identify.apply_answer(row, {"Products": "(Nikon, F3HP, film-cameras)"}, "read it")
    assert (row["State"], row["Notes"]) == ("guessed", "claude: read it")


def test_full_identify_without_a_note_drops_the_quick_marker():
    row = make_row("x1", "a.pdf", "new", Notes="dup: a.pdf")
    identify.apply_answer(row, {"Products": "(Nikon, F3, film-cameras)"}, "unsure", quick=True)
    identify.apply_answer(row, {"Products": "(Nikon, F3HP, film-cameras)"})
    assert (row["State"], row["Notes"]) == ("guessed", "dup: a.pdf")


def test_quick_list_gives_names_only_and_skips_answered(library, capsys):
    items = json.loads(cli(capsys, "--list", "100", "--quick")[1])
    assert len(items) == 3                                     # the three new rows
    assert set(items[0]) == {"FileID", "RawPath", "current"}
    assert all(v for i in items for v in i["current"].values())   # blanks left out
    assert os.listdir(pl.BACKUP_DIR)[0].endswith("-pre-quick-identify.json")
    identify.set_answer("aaa000000001", {"Products": "(Nikon, F3, film-cameras)"}, quick=True)
    listed = [i["FileID"] for i in json.loads(cli(capsys, "--list", "100", "--quick")[1])]
    assert "aaa000000001" not in listed and len(listed) == 2
    # the full /identify still lists it: it's still new
    assert "aaa000000001" in [i["FileID"] for i in json.loads(cli(capsys, "--list", "100")[1])]


def test_quick_set_via_cli(library, capsys):
    code, out = cli(capsys, "aaa000000002", "--quick", "--set", "Products=(Pentax, 67II, film-cameras)")
    assert code == 0
    row = read_library()["aaa000000002"]
    assert (row["State"], row["Products"]) == ("new", "(Pentax, 67II, film-cameras)")
    assert row["Notes"] == "dup: s3/copy.pdf | claude: from filename"


def test_answers_file_applies_many_in_one_save(library, capsys, tmp_path):
    answers = tmp_path / "answers.json"
    answers.write_text(json.dumps([
        {"FileID": "aaa000000001", "set": {"Products": "(Nikon, F3HP, film-cameras)", "DocType": "brochure"},
         "note": "suggests out-of-scope: brochure"},
        {"FileID": "aaa000000002", "set": {}},
        {"FileID": "aaa000000003", "set": {"Products": "(Canon, ZZ-9, film-cameras)"}},      # guessed: skipped
        {"FileID": "nope", "set": {"DocType": "guide"}},
    ]))
    code, out = cli(capsys, "--quick", "--answers", str(answers))
    assert code == 0
    assert "2 saved, 2 skipped" in out
    assert "warning: aaa000000001: DocType 'brochure'" in out
    rows = read_library()
    assert (rows["aaa000000001"]["State"], rows["aaa000000001"]["Products"]) == ("new", "(Nikon, F3HP, film-cameras)")
    assert rows["aaa000000001"]["Notes"].endswith(
        "claude: from filename: suggests out-of-scope: brochure")
    assert identify.is_quick_answered(rows["aaa000000002"])
    assert "ZZ-9" not in rows["aaa000000003"]["Products"]


def test_answers_without_quick_set_guessed(library, capsys, tmp_path):
    answers = tmp_path / "answers.json"
    answers.write_text(json.dumps([{"FileID": "aaa000000001", "set": {"Products": "(Nikon, F3HP, film-cameras)"},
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
                                    "set": {"Source": None, "Products": "(Nikon, F3HP, film-cameras)"}}]))
    assert cli(capsys, "--quick", "--answers", str(answers))[0] == 0
    row = read_library()["aaa000000001"]
    assert (row["Source"], row["Products"]) == ("", "(Nikon, F3HP, film-cameras)")


def test_a_proposal_naming_a_make_with_no_record_is_warned_about(tmp_path, monkeypatch):
    from pipeline import site_records as sr
    (tmp_path / "data/makes").mkdir(parents=True)
    (tmp_path / "data/makes/nikon.md").write_text("---\nname: Nikon\naliases:\n  - Nikkor\n---\n")
    monkeypatch.setitem(sr._REGISTRY, "default", sr.Registry(str(tmp_path)))
    assert identify.product_warnings({"Products": "(Nikkor, F9, film-cameras)"}) == []
    assert identify.product_warnings({"Products": "(Acme, X1, film-cameras)"}) == [
        "Products: (Acme, X1, film-cameras) names a make with no record in data/makes/ "
        "(new make? check its spelling)"]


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


# --------------------------------------------------------------------------- #
# --answers --text: rewriting titles and descriptions, published rows included
# --------------------------------------------------------------------------- #

def text_answers(tmp_path, *answers):
    path = tmp_path / "text.json"
    path.write_text(json.dumps(list(answers)))
    return str(path)


def test_text_dry_run_shows_the_changes_and_writes_nothing(library, capsys, tmp_path):
    before = read_library()
    path = text_answers(tmp_path, {"FileID": "aaa000000007", "set": {
        "TitleOverride": "Kodak Retina IIIc Parts List: Shutter",
        "DescriptionOverride": "Exploded drawings of the shutter."}, "note": "only page 1 legible"})
    code, out = cli(capsys, "--answers", path, "--text", "--dry-run")
    assert code == 0 and read_library() == before
    old = before["aaa000000007"]
    assert f"~~{old['Title']}~~ → Kodak Retina IIIc Parts List: Shutter" in out
    assert "→ Exploded drawings of the shutter." in out
    assert "processed → corrected" in out
    assert "**Note**: only page 1 legible" in out
    assert "would write 1, 0 skipped" in out


def test_text_corrects_a_published_row_and_leaves_its_filename(library, capsys, tmp_path, isolate_paths):
    path = text_answers(tmp_path, {"FileID": "aaa000000007", "set": {
        "TitleOverride": "Kodak Retina IIIc Parts List: Shutter",
        "DescriptionOverride": "Exploded drawings of the shutter."}})
    code, out = cli(capsys, "--answers", path, "--text")
    assert code == 0 and "wrote 1, 0 skipped" in out
    row = read_library()["aaa000000007"]
    assert row["State"] == "corrected"            # process sends it to the Internet Archive
    assert (row["Title"], row["Description"]) == ("Kodak Retina IIIc Parts List: Shutter",
                                                  "Exploded drawings of the shutter.")
    assert row["NewFilename"] == ""                # named after its item, which can't change
    assert list((isolate_paths["BACKUP_DIR"]).glob("*-pre-text.json"))


@pytest.mark.parametrize("file_id", ["aaa000000006", "aaa000000003"])     # ready, guessed
def test_text_keeps_an_unpublished_rows_filename(library, capsys, tmp_path, file_id):
    before = read_library()[file_id]
    filename = os.path.basename(pl.build_output_path(before))
    path = text_answers(tmp_path, {"FileID": file_id, "set": {"TitleOverride": "A New Title"}})
    assert cli(capsys, "--answers", path, "--text")[0] == 0
    row = read_library()[file_id]
    assert row["Title"] == "A New Title" and row["State"] == before["State"]
    assert row["NewFilename"] == os.path.splitext(filename)[0]
    assert os.path.basename(pl.build_output_path(row)) == filename


def test_text_skips_set_aside_rows_and_refuses_other_columns(library, capsys, tmp_path):
    path = text_answers(tmp_path, {"FileID": "aaa000000008", "set": {"TitleOverride": "X"}})
    code, out = cli(capsys, "--answers", path, "--text")
    assert code == 0 and "skipped aaa000000008" in out and "set aside" in out
    before = read_library()
    path = text_answers(tmp_path, {"FileID": "aaa000000007", "set": {"DocType": "guide"}})
    code, out = cli(capsys, "--answers", path, "--text")
    assert code == 1 and "can't set DocType" in out
    assert read_library() == before


def test_text_and_dry_run_need_answers(library, capsys):
    code, out = cli(capsys, "--text")
    assert code == 1 and "go with --answers" in out
