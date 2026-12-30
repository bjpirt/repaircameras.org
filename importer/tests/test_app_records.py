"""library_app.records: the editing rules, without HTTP."""

import pytest

import process_library as pl
from conftest import about, make_row
from library_app import records


def guessed(**kw):
    row = make_row("g1", "a.pdf", "guessed", DocType="repair-manual",
                   Manufacturer="Nikon", Model="F3", **kw)
    pl.derive_row(row)
    return row


def test_save_keeps_state_and_rederives():
    row = guessed()
    records.apply_edit(row, {"Products": about("Nikon", "F3HP")}, "save")
    assert row["State"] == "guessed"
    assert row["Title"] == "Nikon F3HP Repair Manual"


@pytest.mark.parametrize("action,state", [("confirm", "ready"), ("later", "later"), ("error", "error"),
                                          ("out-of-scope", "out-of-scope"),
                                          ("duplicate", "duplicate"), ("multifile", "multifile")])
def test_actions_set_state(action, state):
    row = guessed()
    records.apply_edit(row, {}, action)
    assert row["State"] == state


def test_later_row_still_derives_on_edit():
    row = guessed()
    records.apply_edit(row, {}, "later")
    records.apply_edit(row, {"Products": about("Nikon", "FM2")}, "save")
    assert (row["State"], row["Title"]) == ("later", "Nikon FM2 Repair Manual")


def test_confirm_derives_before_freezing():
    row = guessed()
    records.apply_edit(row, {"Products": about("Nikon", "F4")}, "confirm")
    assert (row["State"], row["Title"]) == ("ready", "Nikon F4 Repair Manual")


def test_ready_rows_keep_hand_written_derived_columns():
    row = make_row("r1", "a.pdf", "ready", Manufacturer="Leica", Model="M3",
                   DocType="service-manual", Title="Leica M3 (hand)", Description="Hand")
    records.apply_edit(row, {"Products": about("Leica", "M2")}, "save")
    assert (row["Products"], row["Title"], row["Description"]) == (
        about("Leica", "M2"), "Leica M3 (hand)", "Hand")


@pytest.mark.parametrize("state", ["uploaded", "archived", "processed"])
def test_rows_on_the_archive_are_read_only(state):
    row = make_row("p1", "a.pdf", state, Products="leica/m3", ArchiveId="repaircameras-x")
    with pytest.raises(records.EditError) as e:
        records.apply_edit(row, {"Products": "leica/m2"}, "save")
    assert e.value.status == 409 and row["Products"] == "leica/m3"
    assert records.record_view(row)["read_only"]


@pytest.mark.parametrize("state", ["uploaded", "archived", "processed"])
def test_cannot_set_an_archive_state_by_hand(state):
    with pytest.raises(records.EditError) as e:
        records.apply_edit(guessed(), {"State": state}, "save")
    assert "set by process" in str(e.value)


def archived_row(**kw):
    return make_row("p1", "a.pdf", "archived", Products="leica/m3", ArchiveId="repaircameras-x",
                    ArchiveThumbnail="2026-11-20", Title="Hand title", **kw)


def test_correct_applies_the_edits_and_marks_it_corrected():
    row = archived_row()
    records.apply_edit(row, {"TitleOverride": "Corrected", "State": "archived"}, "correct")
    assert (row["State"], row["ArchiveId"], row["Title"]) == \
        ("corrected", "repaircameras-x", "Corrected")
    view = records.record_view(row)
    assert not view["read_only"] and view["returns_to"] == "archived"
    records.apply_edit(row, {"Notes": "again", "State": "corrected"}, "save")   # editable still
    assert row["Notes"] == "again" and row["State"] == "corrected"


def test_a_published_pdf_can_only_take_its_items_name():
    row = archived_row()
    with pytest.raises(records.EditError, match="named after its item"):
        records.apply_edit(row, {"NewFilename": "something-else"}, "correct")
    records.apply_edit(row, {"NewFilename": "x"}, "correct")      # repaircameras-x → x.pdf
    assert row["State"] == "corrected"


def test_only_rows_on_the_archive_can_be_corrected():
    with pytest.raises(records.EditError):
        records.apply_edit(guessed(), {}, "correct")


@pytest.mark.parametrize("action", ["confirm", "later", "error", "out-of-scope", "duplicate",
                                    "multifile"])
def test_a_corrected_row_cannot_be_set_aside(action):
    row = make_row("p1", "a.pdf", "corrected", ArchiveId="repaircameras-x", RepoUpdated="d")
    with pytest.raises(records.EditError) as e:
        records.apply_edit(row, {}, action)
    assert e.value.status == 409 and row["State"] == "corrected"
    records.apply_edit(row, {"State": "guessed"}, "save")       # the form's State is ignored
    assert row["State"] == "corrected"


def test_corrected_cannot_be_picked_by_hand():
    with pytest.raises(records.EditError) as e:
        records.apply_edit(guessed(), {"State": "corrected"}, "save")
    assert "set by process" in str(e.value)


def test_preview_of_a_read_only_row_previews_the_correction():
    row = archived_row()
    result = records.preview(row, {"TitleOverride": "New"}, [row])
    assert result["derived"]["Title"] == "New" and row["Title"] == "Hand title"


def test_cannot_set_unknown_state():
    with pytest.raises(records.EditError):
        records.apply_edit(guessed(), {"State": "bogus"}, "save")
    with pytest.raises(records.EditError):
        records.apply_edit(guessed(), {}, "explode")


def test_only_editable_columns_change():
    row = guessed(ArchiveId="")
    records.apply_edit(row, {"FileID": "hacked", "ArchiveId": "x", "Title": "Mine",
                             "Products": about("Nikon", "F2")}, "save")
    assert row["FileID"] == "g1" and row["ArchiveId"] == ""
    assert row["Title"] == "Nikon F2 Repair Manual"            # derived, not taken from input


def test_values_trimmed_and_issue_date_normalised():
    row = make_row("i1", "a.pdf", "guessed", DocType="issue", Series="camera-craftsman")
    warnings = records.apply_edit(row, {"IssueDate": " May-June 1960 ", "Source": "  official "},
                                "save")
    assert row["IssueDate"] == "1960-0506" and row["Source"] == "official" and warnings == []
    warnings = records.apply_edit(row, {"IssueDate": "someday"}, "save")
    assert any("IssueDate" in w for w in warnings)


def test_unknown_vocabulary_warns_but_saves():
    row = guessed()
    warnings = records.apply_edit(row, {"DocType": "brochure"}, "save")
    assert row["DocType"] == "brochure" and any("DocType" in w for w in warnings)


def test_preview_does_not_change_row_and_flags_clash():
    row = guessed()
    other = guessed()
    other["FileID"] = "g2"
    before = dict(row)
    result = records.preview(row, {"Products": about("Nikon", "F3HP")}, [row, other])
    assert row == before
    assert result["derived"]["Title"] == "Nikon F3HP Repair Manual"
    result = records.preview(row, {}, [row, other])
    assert any("also g2 (guessed)'s" in w for w in result["warnings"])


def test_cannot_confirm_onto_another_rows_file(monkeypatch):
    published = guessed()
    published.update(FileID="p1", State="processed",
                     ArchiveId="repaircameras-nikon-f3-repair-manual")
    mine = guessed()
    monkeypatch.setattr(records, "open_library", lambda: (FakeStore(), [published, mine]))
    with pytest.raises(records.EditError) as e:
        records.save_edit("g1", {}, "confirm")
    assert e.value.status == 409 and "different Filename" in str(e.value)
    view = records.save_edit("g1", {"NewFilename": "nikon-f3-repair-manual-2"}, "confirm")
    assert view["row"]["State"] == "ready"


def test_confirming_a_row_about_no_product_needs_its_title_and_description(monkeypatch):
    row = make_row("g1", "s3/Bellows.pdf", "guessed", DocType="book")
    pl.derive_row(row)
    monkeypatch.setattr(records, "open_library", lambda: (FakeStore(), [row]))
    with pytest.raises(records.EditError) as e:
        records.save_edit("g1", {"TitleOverride": "Replacement Bellows"}, "confirm")
    assert e.value.status == 400
    assert "Library, which needs DescriptionOverride" in str(e.value)
    assert row["State"] == "guessed"                      # refused: nothing changed
    view = records.save_edit("g1", {"TitleOverride": "Replacement Bellows",
                                    "DescriptionOverride": "Making new bellows."}, "confirm")
    assert view["row"]["State"] == "ready" and view["library"] is True
    assert view["row"]["OutputPath"] == "library/replacement-bellows.pdf"


def test_preview_says_a_row_about_no_product_goes_in_the_library():
    row = make_row("g1", "s3/Bellows.pdf", "guessed", DocType="book")
    result = records.preview(row, {}, [row])
    assert result["library"] is True
    assert any("put it in the Library" in w for w in result["warnings"])
    done = records.preview(row, {"TitleOverride": "T", "DescriptionOverride": "D"}, [row])
    assert not any("Library" in w for w in done["warnings"])
    product = records.preview(row, {"Products": about("Nikon", "F3")}, [row])
    assert product["library"] is False


def test_a_set_aside_row_with_no_product_is_not_nagged():
    row = make_row("g1", "s3/Brochure.pdf", "out-of-scope", DocType="guide")
    assert not any("Library" in w for w in records.preview(row, {}, [row])["warnings"])


class FakeStore:
    def save(self, rows):
        pass


def test_claude_note():
    assert records.claude_note("dup: x | claude: suggests error: brochure") == \
        "suggests error: brochure"
    assert records.claude_note("dup: x") == ""


def test_pdf_path_stays_inside_incoming(app_library):
    with pytest.raises(records.EditError):
        records.pdf_path(make_row("x", "../library.json"))
    with pytest.raises(records.EditError):
        records.pdf_path(make_row("x", "missing.pdf"))
    assert records.pdf_path(make_row("x", "s3/Nikon-F3-Repair.pdf")).endswith(".pdf")


def test_metadata_lists_vocabularies(app_library):
    _store, rows = records.open_library()
    meta = records.metadata(rows)
    assert "guessed" in meta["states"]
    assert ["service-manual", "Service Manual"] in meta["doc_types"]
    assert {"issue", "article", "lesson"} <= set(meta["series_doc_types"])
    assert "service-manual" not in meta["series_doc_types"]
    assert "Leica" in meta["makes"] and "M3" in meta["models_by_make"]["Leica"]


def test_author_override_wins_and_is_kept():
    row = guessed()
    records.apply_edit(row, {"DocType": "repair-guide", "Source": "third-party"}, "save")
    assert row["Author"] == ""                                   # a guide: blank by default
    records.apply_edit(row, {"AuthorOverride": "Mel Parker Jones"}, "save")
    assert row["Author"] == "Mel Parker Jones"
    records.apply_edit(row, {"Products": about("Nikon", "F4")}, "save")             # re-derivation keeps it
    assert row["Author"] == "Mel Parker Jones"
    records.apply_edit(row, {"AuthorOverride": ""}, "save")      # blank = generated again
    assert row["Author"] == ""


def test_author_override_reaches_a_frozen_row():
    row = make_row("r1", "a.pdf", "ready", Manufacturer="Leica", Model="M3",
                   DocType="repair-guide", Title="Leica M3 (hand)", Author="")
    records.apply_edit(row, {"AuthorOverride": "Dan Mitchell"}, "save")
    assert (row["Author"], row["Title"]) == ("Dan Mitchell", "Leica M3 (hand)")


def test_title_and_description_overrides_follow_edits_and_clear():
    row = guessed()
    records.apply_edit(row, {"TitleOverride": "Nikon F3 Manual (Russian)",
                             "DescriptionOverride": "In Russian"}, "save")
    assert (row["Title"], row["Description"]) == ("Nikon F3 Manual (Russian)", "In Russian")
    records.apply_edit(row, {"Products": about("Nikon", "F4")}, "save")             # re-derivation keeps them
    assert row["Title"] == "Nikon F3 Manual (Russian)"
    records.apply_edit(row, {"TitleOverride": "", "DescriptionOverride": ""}, "save")
    assert (row["Title"], row["Description"]) == ("Nikon F4 Repair Manual",
                                                  "Repair Manual for the Nikon F4")


def test_title_and_description_overrides_reach_a_frozen_row():
    row = make_row("r1", "a.pdf", "ready", Manufacturer="Leica", Model="M3",
                   DocType="service-manual", Title="Leica M3 (hand)", Description="Hand")
    records.apply_edit(row, {"TitleOverride": "Leica M3 Service Manual (German)"}, "save")
    assert (row["Title"], row["Description"]) == ("Leica M3 Service Manual (German)", "Hand")
    records.apply_edit(row, {"DescriptionOverride": "German edition"}, "save")
    assert row["Description"] == "German edition"


def test_preview_gives_the_filename_the_title_makes():
    row = guessed()
    out = records.preview(row, {"TitleOverride": "Nikon F3 Manual (Russian)",
                                "NewFilename": "mine"}, [row])
    assert out["generated"]["Filename"] == "nikon-f3-manual-russian"   # without NewFilename
    assert out["derived"]["OutputPath"].endswith("/mine.pdf")
    frozen = make_row("r1", "a.pdf", "ready", Products=about("Leica", "M3"),
                      OutputPath="film-cameras/Leica/leica-m3-service-manual.pdf")
    assert records.preview(frozen, {}, [frozen])["generated"]["Filename"] == \
        "leica-m3-service-manual"


def test_preview_shows_a_title_override():
    row = guessed()
    out = records.preview(row, {"TitleOverride": "Custom"}, [row])
    assert out["derived"]["Title"] == "Custom" and row["Title"] == "Nikon F3 Repair Manual"


def test_preview_reports_the_title_without_its_override():
    row = guessed()
    result = records.preview(row, {"TitleOverride": "Mine"}, [row])
    assert result["derived"]["Title"] == "Mine"
    assert result["generated"]["Title"] == "Nikon F3 Repair Manual"


def test_a_frozen_rows_generated_title_is_its_saved_one():
    row = archived_row()
    assert records.preview(row, {}, [row])["generated"]["Title"] == "Hand title"


# --- Withdrawn: on IA, kept off the site ------------------------------------ #

def processed_row(state="processed", **kw):
    return make_row("p1", "a.pdf", state, Products="leica/m3", ArchiveId="repaircameras-x",
                    ArchiveThumbnail="2026-11-20", RepoUpdated="2026-11-21", **kw)


def test_withdraw_a_processed_row_with_its_reason():
    row = processed_row(Notes="earlier")
    records.apply_edit(row, {"Notes": "earlier | withdrawn: replaced by p2", "Products": "leica/m2"}, "withdraw")
    assert (row["State"], row["Notes"], row["Products"]) == ("withdrawn", "earlier | withdrawn: replaced by p2", "leica/m3")
    view = records.record_view(row)
    assert view["read_only"] and view["withdrawn"]
    assert not view["correctable"] and not view["withdrawable"]


def test_withdraw_needs_a_reason():
    with pytest.raises(records.EditError, match="say why"):
        records.apply_edit(processed_row(), {"Notes": " "}, "withdraw")


@pytest.mark.parametrize("state", ["guessed", "ready", "uploaded", "archived", "corrected"])
def test_only_a_processed_row_can_be_withdrawn(state):
    row = make_row("p1", "a.pdf", state, ArchiveId="repaircameras-x")
    with pytest.raises(records.EditError, match="only a processed row"):
        records.apply_edit(row, {"Notes": "why"}, "withdraw")
    assert row["State"] == state


def test_a_withdrawn_row_is_read_only_and_cannot_be_corrected():
    row = processed_row("withdrawn")
    for action in ("save", "correct"):
        with pytest.raises(records.EditError):
            records.apply_edit(row, {"Products": "leica/m2"}, action)
    assert (row["State"], row["Products"]) == ("withdrawn", "leica/m3")


def test_restore_returns_it_to_where_its_dates_say():
    row = processed_row("withdrawn")
    records.apply_edit(row, {}, "restore")
    assert row["State"] == "processed"
    with pytest.raises(records.EditError, match="only a withdrawn row"):
        records.apply_edit(row, {}, "restore")


def test_withdrawn_cannot_be_picked_by_hand_or_offered():
    with pytest.raises(records.EditError, match="Withdraw button"):
        records.apply_edit(guessed(), {"State": "withdrawn"}, "save")
    assert "withdrawn" in records.metadata([])["pipeline_states"]


def test_a_withdrawn_row_keeps_its_identifier_from_others():
    import clashes
    mine = make_row("n1", "b.pdf", "ready", ArchiveId="repaircameras-x")
    assert clashes.clashes(mine, [processed_row("withdrawn"), mine])


# -- Products ------------------------------------------------------------------------

@pytest.fixture
def checkout(tmp_path):
    """A checkout with a few records, named in config.json as process finds it."""
    import json
    from pipeline import config
    root = tmp_path / "repo"
    for path, text in {
        "data/makes/nikon.md": "---\nname: Nikon\n---\n",
        "data/products/nikon/f2.md": "---\nmodel: F2\nproductType: film-cameras\n---\n",
        "data/products/nikon/f3.md": "---\nmodel: F3\nproductType: film-cameras\n---\n",
    }.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(text)
    with open(config.CONFIG_PATH, "w") as fh:
        json.dump({"repo_path": str(root)}, fh)
    return root


def test_confirm_swaps_a_proposal_with_a_record_for_its_id(checkout):
    row = guessed()
    records.apply_edit(row, {}, "confirm", records=records.registry())
    assert row["Products"] == "nikon/f3"


def test_confirm_makes_the_proposed_products(checkout):
    row = guessed()
    warnings = records.apply_edit(
        row, {"Products": "(Nikon, F3HP, film-cameras), nikon/f3",
              "RelatedProducts": "(Nikon, MD-4, camera-accessories)"},
        "confirm", records=records.registry())
    assert row["Products"] == "nikon/f3hp, nikon/f3"
    assert row["RelatedProducts"] == "nikon/md-4"
    assert (checkout / "data/products/nikon/f3hp.md").exists()
    assert "made data/products/nikon/md-4.md" in warnings
    assert row["Title"] == "Nikon F3HP Repair Manual"


def test_saving_keeps_proposals_and_names_the_document_after_the_first(checkout):
    row = guessed()
    records.apply_edit(row, {"Products": "(Nikon, F3HP, film-cameras)"}, "save",
                       records=records.registry())
    assert row["Products"] == "(Nikon, F3HP, film-cameras)"
    assert row["Title"] == "Nikon F3HP Repair Manual"
    assert not (checkout / "data/products/nikon/f3hp.md").exists()


def test_confirm_keeps_typed_products(checkout):
    row = guessed()
    records.apply_edit(row, {"Products": "nikon/f2 ,nikon/f2, nikon/f3"}, "confirm",
                       records=records.registry())
    assert row["Products"] == "nikon/f2, nikon/f3"                 # tidied, as typed
    assert row["Title"] == "Nikon F2 Repair Manual"                # the first names it


def test_products_must_be_ids_or_proposals():
    with pytest.raises(records.EditError, match="isn't a product id"):
        records.apply_edit(guessed(), {"Products": "Nikon F2"}, "save")
    with pytest.raises(records.EditError, match="needs a product type"):
        records.apply_edit(guessed(), {"RelatedProducts": "(Nikon, F2, cameras)"}, "save")


def test_preview_shows_the_products_confirming_would_fill(checkout):
    row = guessed(RelatedProducts="nikon/f2")
    result = records.preview(row, {"Products": about("Nikon", "F3HP")}, [row])
    assert [(p["id"], p["new"], p["known"]) for p in result["products"]["Products"]] == \
        [("(Nikon, F3HP, film-cameras)", True, False)]
    assert [p["id"] for p in result["products"]["RelatedProducts"]] == ["nikon/f2"]
    assert not (checkout / "data/products/nikon/f3hp.md").exists()     # preview makes nothing


def test_preview_warns_about_unknown_ids_and_proposals_with_records(checkout):
    row = guessed()
    result = records.preview(row, {"Products": "nikon/f9, (Nikon, F-2, film-cameras)"}, [row])
    assert any("nikon/f9 has no record" in w for w in result["warnings"])
    assert any("(Nikon, F-2, film-cameras) is nikon/f2" in w for w in result["warnings"])


def test_preview_says_what_the_document_is_about(checkout):
    row = guessed()
    result = records.preview(row, {"Products": "nikon/f2, nikon/f3"}, [row])
    assert result["product"] == {"Manufacturer": "Nikon", "Model": "F2",
                                 "ProductType": "film-cameras"}
    issue = make_row("i1", "a.pdf", "guessed", DocType="issue", Series="camera-craftsman",
                     Products="nikon/f2")
    assert records.preview(issue, {}, [issue])["product"] == {
        "Manufacturer": "", "Model": "", "ProductType": ""}


def test_adding_finding_and_retyping_products(checkout):
    assert records.add_product({"make": "Gossen", "model": "Lunasix 3",
                                "productType": "meters", "aliases": "Luna-Pro, "}) == \
        {"id": "gossen/lunasix-3",
         "made": ["data/makes/gossen.md", "data/products/gossen/lunasix-3.md"]}
    assert records.add_product({"make": "nikon", "model": "F-2", "productType": "lenses"}) == \
        {"id": "nikon/f2", "made": []}
    assert [p["id"] for p in records.search_products("luna pro")] == ["gossen/lunasix-3"]
    assert records.search_products("nikon f3") == [
        {"id": "nikon/f3", "name": "Nikon F3", "productType": "film-cameras"}]
    records.set_product_type({"id": "nikon/f3", "productType": "lenses"})
    assert records.search_products("f3")[0]["productType"] == "lenses"
    with pytest.raises(records.EditError, match="make and a model"):
        records.add_product({"make": "Gossen"})
    with pytest.raises(records.EditError, match="no product"):
        records.set_product_type({"id": "nikon/f9", "productType": "lenses"})


def test_setting_a_products_specs(checkout):
    specs = {"styles": ["zoom"], "mounts": ["nikon-f"], "focalLength": "70-210", "maxAperture": "4"}
    records.add_product({"make": "Nikon", "model": "Zoom", "productType": "lenses", "specs": specs})
    path = checkout / "data/products/nikon/zoom.md"
    assert "focalLength:\n  min: 70\n  max: 210\nmaxAperture: 4\n" in path.read_text()

    result = records.set_product_specs({"id": "nikon/zoom", "specs": {**specs, "maxAperture": ""}})
    assert result["specs"] == {**specs, "film": [], "maxAperture": ""}
    row = guessed()
    shown = records.preview(row, {"Products": "nikon/zoom, nikon/f9"}, [row])["products"]["Products"]
    assert shown[0]["summary"] == "Zoom · Nikon F · 70-210mm"
    assert shown[0]["specs"] == result["specs"] and shown[1]["summary"] == ""

    assert records.set_product_type({"id": "nikon/zoom", "productType": "tools"})["removed"] == \
        ["Zoom", "Nikon F", "focal length"]
    with pytest.raises(records.EditError, match="isn't one for tools"):
        records.set_product_specs({"id": "nikon/zoom", "specs": specs})
    with pytest.raises(records.EditError, match="no product"):
        records.set_product_specs({"id": "nikon/f9", "specs": {}})


def test_the_preview_says_why_a_spec_is_blank(checkout):
    records.add_product({"make": "Nikon", "model": "One", "productType": "film-cameras"})
    path = checkout / "data/products/nikon/one.md"
    path.write_text(path.read_text().replace(
        "film-cameras\n", "film-cameras\nspecsChecked:\n  mounts: \"none: fixed lens\"\n"))
    row = guessed()
    [shown] = records.preview(row, {"Products": "nikon/one"}, [row])["products"]["Products"]
    assert shown["checked"] == {"mounts": "none: fixed lens"}


def test_a_product_with_a_bad_spec_isnt_made(checkout):
    with pytest.raises(records.EditError, match="focal length"):
        records.add_product({"make": "Leitz", "model": "Elmar", "productType": "lenses",
                             "specs": {"focalLength": "short"}})
    assert not (checkout / "data/makes/leitz.md").exists()


def test_the_form_is_offered_each_types_specs():
    offered = records.metadata([])["product_specs"]
    assert ["slr", "SLR"] in offered["film-cameras"]["styles"] and offered["lenses"]["lens"]


def test_preview_without_a_checkout_says_so():
    row = guessed()
    result = records.preview(row, {}, [row])
    assert result["products"] == {}
    assert any("can't find the repaircameras.org checkout" in w for w in result["warnings"])
