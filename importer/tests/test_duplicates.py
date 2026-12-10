"""duplicates.py: suspected duplicates by make + model + page count."""

import json

import pytest

import duplicates
import identify
import process_library as pl
from conftest import make_row, read_library


def row(fid, state="guessed", make="Leica", model="M3", pages="100", **kw):
    return make_row(fid, f"{fid}.pdf", state, Manufacturer=make, Model=model,
                    Pages=pages, **kw)


@pytest.mark.parametrize("a,b,similar", [
    (100, 100, True), (100, 90, True), (100, 89, False),   # 10% of the larger
    (3, 5, True), (3, 6, False),                           # at least 2 pages slack
    (177, 168, True), (140, 123, False),                   # OM-1 scans; Leica IIIf docs
])
def test_similar_pages(a, b, similar):
    assert duplicates.similar_pages(a, b) is similar
    assert duplicates.similar_pages(b, a) is similar


def test_model_key_ignores_case_and_punctuation():
    assert duplicates.model_key(row("a", make="olympus", model="OM10")) == \
        duplicates.model_key(row("b", make="Olympus", model="OM-10"))
    assert duplicates.model_key(row("a", model="")) is None
    assert duplicates.model_key(row("a", make="")) is None


def test_candidates_closest_first():
    me = row("me", pages="100")
    rows = [me, row("far", pages="80"), row("near", pages="101", state="processed"),
            row("mid", pages="95", state="ready"), row("other", model="M2"),
            row("aside", state="error"), row("oos", state="out-of-scope"), row("nopages", pages="")]
    assert duplicates.candidates(me, rows) == ["near", "mid"]


def test_refresh_only_writes_rows_the_pipeline_owns():
    rows = [row("new1", "new"), row("gss1"), row("rdy1", "ready", DuplicateOf="old"),
            row("prc1", "processed")]
    assert duplicates.refresh(rows) == 2
    by_id = {r["FileID"]: r for r in rows}
    assert by_id["new1"]["DuplicateOf"] == "gss1, prc1, rdy1"
    assert by_id["gss1"]["DuplicateOf"] == "new1, prc1, rdy1"
    assert by_id["rdy1"]["DuplicateOf"] == "old"               # frozen
    assert by_id["prc1"]["DuplicateOf"] == ""
    assert duplicates.refresh(rows) == 0                       # idempotent


def test_refresh_clears_stale_suggestions():
    me = row("me", DuplicateOf="gone")
    assert duplicates.refresh([me]) == 1 and me["DuplicateOf"] == ""


def test_refresh_clears_rows_set_aside():
    rows = [row("a"), row("b", "duplicate", DuplicateOf="a")]
    duplicates.refresh(rows)
    assert [r["DuplicateOf"] for r in rows] == ["", ""]


def test_dismissal_on_either_side_suppresses_the_pair():
    a, b, c = row("a"), row("b"), row("c")
    duplicates.dismiss(a, "b")
    duplicates.refresh([a, b, c])
    assert a["DuplicateOf"] == "c" and b["DuplicateOf"] == "c"


def test_dismiss_keeps_other_notes_and_accumulates():
    a = row("a", Notes="dup: x.pdf | claude: unsure")
    duplicates.dismiss(a, "b")
    duplicates.dismiss(a, "c")
    duplicates.dismiss(a, "b")
    assert a["Notes"] == "dup: x.pdf | claude: unsure | not-dup: b, c"
    assert duplicates.dismissed(a) == {"b", "c"}


def test_scan_fills_duplicate_of(raw_pdfs):
    fid = raw_pdfs["found/olympus_om1.pdf"]
    rows = pl.load_library()
    next(r for r in rows if r["FileID"] == fid).update(Products="(Leica, M3, film-cameras)")
    pl.save_library(rows)
    pl._STORE = None
    try:
        pl.main(["scan", "--no-fingerprint"])
    except SystemExit as e:
        assert e.code == 0
    assert read_library()[fid]["DuplicateOf"] == raw_pdfs["s3/Leica-M3-Service.pdf"]


def test_identify_fills_duplicate_of(library):
    identify.set_answer("aaa000000005", {"Products": "(Leica, M3, film-cameras)"})
    assert read_library()["aaa000000005"]["DuplicateOf"] == "aaa000000006"


# -- page-level matches from find_duplicates.py --------------------------------

from conftest import write_page_results  # noqa: E402


def lib():
    return [make_row("big", "found/compilation.pdf", "guessed", Manufacturer="Kodak",
                     Model="Various", Pages="200"),
            make_row("pub", "s3/retina-parts.pdf", "processed", Manufacturer="Kodak",
                     Model="Retina IIIc", Pages="24"),
            make_row("twin", "s3/twin.pdf", "processed", Manufacturer="Kodak",
                     Model="Various", Pages="198"),
            make_row("lens", "s3/lens.pdf", "new", Pages="50")]


def test_no_results_file_means_no_page_matches():
    assert duplicates.load_page_matches(lib()) == {}


def test_page_matches_both_ways_with_runs_from_each_side():
    write_page_results(("contains", "s3/retina-parts.pdf", "found/compilation.pdf",
                        24, 200, 24, [(1, 24, 51, 74)]))
    matches = duplicates.load_page_matches(lib())
    assert matches["pub"]["big"]["runs"] == [{"from": 1, "to": 24, "other_from": 51, "other_to": 74}]
    assert matches["big"]["pub"]["runs"] == [{"from": 51, "to": 74, "other_from": 1, "other_to": 24}]
    assert (matches["big"]["pub"]["pages"], matches["big"]["pub"]["other_pages"]) == (200, 24)


def test_small_overlaps_and_unknown_files_ignored():
    write_page_results(("overlap", "found/compilation.pdf", "s3/lens.pdf", 200, 50, 5, []),
                       ("overlap", "s3/lens.pdf", "s3/retina-parts.pdf", 50, 24, 12, []),
                       ("identical", "s3/gone.pdf", "s3/lens.pdf", 50, 50, 50, []))
    matches = duplicates.load_page_matches(lib())
    assert set(matches) == {"lens", "pub"}                 # 12 of 24 pages is half: counts


def test_page_results_are_read_again_when_the_file_changes():
    write_page_results(("contains", "s3/retina-parts.pdf", "found/compilation.pdf",
                        24, 200, 24, [(1, 24, 51, 74)]))
    assert set(duplicates.load_page_matches(lib())) == {"pub", "big"}
    write_page_results(("identical", "s3/lens.pdf", "found/compilation.pdf", 50, 50, 50, []))
    assert set(duplicates.load_page_matches(lib())) == {"lens", "big"}


def test_page_results_through_a_linked_folder(tmp_path):
    """Paths are matched once their folders are resolved: raw-files/ reached
    through a symlink still matches RawPath."""
    link = tmp_path / "linked-raw"
    link.symlink_to(pl.INCOMING)
    write_page_results(("contains", "s3/retina-parts.pdf", "found/compilation.pdf",
                        24, 200, 24, [(1, 24, 51, 74)]))
    with open(duplicates.PAGE_RESULTS_PATH) as f:
        data = json.load(f)
    for rel in data["relationships"]:
        rel["a"] = rel["a"].replace(str(pl.INCOMING), str(link))
    with open(duplicates.PAGE_RESULTS_PATH, "w") as f:
        json.dump(data, f)
    assert set(duplicates.load_page_matches(lib())) == {"pub", "big"}


def test_page_matches_come_first_then_metadata():
    rows = lib()
    write_page_results(("contains", "s3/retina-parts.pdf", "found/compilation.pdf",
                        24, 200, 24, [(1, 24, 51, 74)]))
    duplicates.refresh(rows)
    assert rows[0]["DuplicateOf"] == "pub, twin"           # page match, then make/model/pages


def test_page_matches_respect_dismissals_and_set_aside():
    rows = lib()
    write_page_results(("identical", "found/compilation.pdf", "s3/twin.pdf", 200, 198, 198, []),
                       ("contains", "s3/retina-parts.pdf", "found/compilation.pdf",
                        24, 200, 24, []))
    duplicates.dismiss(rows[0], "twin")
    rows[1]["State"] = "error"
    duplicates.refresh(rows)
    assert rows[0]["DuplicateOf"] == ""


# -- how sure: certain / probable / possible -----------------------------------

def pair_matches(verdict, pages_a, pages_b, matched):
    """page_matches for a pair a~b, as load_page_matches returns them."""
    rel = {"verdict": verdict, "matched": matched, "runs": []}
    return {"a": {"b": {**rel, "pages": pages_a, "other_pages": pages_b}},
            "b": {"a": {**rel, "pages": pages_b, "other_pages": pages_a}}}


@pytest.mark.parametrize("verdict, pages_a, pages_b, matched, level", [
    ("identical", 176, 176, 176, "certain"),
    ("identical", 176, 176, 168, "certain"),       # 95.5%
    ("identical", 176, 176, 166, "probable"),      # 94.3%
    ("identical", 176, 176, 143, "possible"),      # 81%: e.g. rotated fold-outs
    ("contains", 200, 24, 24, "probable"),         # a short file inside a long one
    ("contains", 177, 176, 176, "probable"),       # an extra cover: not certain
    ("overlap", 120, 120, 61, "possible"),
])
def test_confidence_from_page_evidence(verdict, pages_a, pages_b, matched, level):
    a, b = row("a"), row("b")
    rating = duplicates.confidence(a, b, pair_matches(verdict, pages_a, pages_b, matched))
    assert rating["level"] == level
    assert str(matched) in rating["reason"]
    # The same both ways round.
    assert duplicates.confidence(b, a, pair_matches(verdict, pages_a, pages_b,
                                                     matched))["level"] == level


def test_confidence_without_page_evidence_is_possible():
    a, b = row("a"), row("b")
    rating = duplicates.confidence(a, b, {})
    assert rating["level"] == "possible" and "no page-by-page evidence" in rating["reason"]
    b["Notes"] = "content-dup of a"
    assert "middle page matches" in duplicates.confidence(a, b, {})["reason"]


def test_levels_rate_each_suspect():
    rows = lib()
    write_page_results(("identical", "found/compilation.pdf", "s3/twin.pdf",
                        200, 200, 200, [(1, 200, 1, 200)]))
    rows[2]["Pages"] = "200"
    duplicates.refresh(rows)
    assert duplicates.levels(rows[0], rows)["twin"]["level"] == "certain"
    assert duplicates.all_levels(rows) == {"big": duplicates.levels(rows[0], rows)}


# -- settling the certain ones -------------------------------------------------

def settle_lib():
    def r(fid, state, pages="100", **kw):
        return make_row(fid, f"s/{fid}.pdf", state, Pages=pages, **kw)
    return [r("pub", "processed"), r("new1", "new"), r("gss1", "guessed"),
            r("new2", "new"), r("gss2", "guessed"), r("rdy", "ready"),
            r("ltr", "later"), r("prob", "new"), r("other", "new")]


def same_scan(*pairs, matched=100, pages=100, verdict="identical"):
    write_page_results(*[(verdict, f"s/{a}.pdf", f"s/{b}.pdf", pages, pages, matched,
                          [(1, matched, 1, matched)]) for a, b in pairs])


def test_settle_keeps_the_archive_copy_across_a_group():
    rows = settle_lib()
    same_scan(("new1", "pub"), ("gss1", "new1"))          # gss1 joins via new1
    settled = duplicates.settle(rows)
    by_id = {r["FileID"]: r for r in rows}
    assert sorted((d["FileID"], k["FileID"]) for d, k, _ in settled) == \
        [("gss1", "pub"), ("new1", "pub")]
    assert by_id["new1"]["State"] == by_id["gss1"]["State"] == "duplicate"
    assert by_id["new1"]["Notes"].endswith("duplicate of pub")
    assert by_id["pub"]["State"] == "processed"
    assert by_id["new1"]["DuplicateOf"] == ""             # spent
    assert "same scan" in settled[0][2]


def test_settle_new_pair_prefers_guessed_then_pages():
    rows = settle_lib()
    same_scan(("new2", "gss2"))
    assert [(d["FileID"], k["FileID"]) for d, k, _ in duplicates.settle(rows)] == \
        [("new2", "gss2")]
    rows = settle_lib()
    rows[1]["Pages"] = "100"
    rows[3]["Pages"] = "100"
    same_scan(("new1", "new2"))                            # tie: FileID decides
    assert [(d["FileID"], k["FileID"]) for d, k, _ in duplicates.settle(rows)] == \
        [("new2", "new1")]


def test_settle_prefers_a_folder_over_unreviewed_copies_elsewhere():
    rows = settle_lib()
    rows[3]["RawPath"] = "oleson/new2.pdf"                 # new, fewer pages than gss2
    rows[3]["Pages"] = "90"
    same_scan(("new2", "gss2"))
    write_page_results(("identical", "oleson/new2.pdf", "s/gss2.pdf", 100, 100, 100,
                        [(1, 100, 1, 100)]))
    settled = duplicates.settle(rows, prefer=["oleson/"])
    assert [(d["FileID"], k["FileID"]) for d, k, _ in settled] == [("gss2", "new2")]
    # Without the preference the guessed copy is kept, as before.
    rows = settle_lib()
    rows[3]["RawPath"] = "oleson/new2.pdf"
    assert [(d["FileID"], k["FileID"]) for d, k, _ in duplicates.settle(rows)] == \
        [("new2", "gss2")]


def test_settle_preference_never_beats_the_archive_copy():
    rows = settle_lib()
    rows[1]["RawPath"] = "oleson/new1.pdf"
    write_page_results(("identical", "oleson/new1.pdf", "s/pub.pdf", 100, 100, 100,
                        [(1, 100, 1, 100)]))
    settled = duplicates.settle(rows, prefer=["oleson"])
    assert [(d["FileID"], k["FileID"]) for d, k, _ in settled] == [("new1", "pub")]


def test_settle_never_sets_aside_reviewed_parked_or_archived_rows():
    rows = settle_lib()
    same_scan(("rdy", "new1"), ("ltr", "rdy"), ("pub", "rdy"))
    settled = duplicates.settle(rows)
    by_id = {r["FileID"]: r for r in rows}
    # Only the new row goes — to the ready row it matches. (Groups are built from
    # new/guessed rows' suspects, so ready~pub isn't a link and both stay.)
    assert [(d["FileID"], k["FileID"]) for d, k, _ in settled] == [("new1", "rdy")]
    assert by_id["pub"]["State"] == "processed"
    assert (by_id["rdy"]["State"], by_id["ltr"]["State"]) == ("ready", "later")


def test_settle_leaves_probable_and_dismissed_pairs():
    rows = settle_lib()
    write_page_results(("identical", "s/prob.pdf", "s/pub.pdf", 100, 100, 92, []),
                       ("identical", "s/other.pdf", "s/pub.pdf", 100, 100, 100, []))
    duplicates.dismiss(rows[8], "pub")
    assert duplicates.settle(rows) == []
    assert rows[7]["State"] == "new" and rows[7]["DuplicateOf"] == "pub"


def test_scan_settle_duplicates_and_dry_run(raw_pdfs, capsys):
    om1, m3 = raw_pdfs["found/olympus_om1.pdf"], raw_pdfs["s3/Leica-M3-Service.pdf"]
    write_page_results(("identical", "found/olympus_om1.pdf", "s3/Leica-M3-Service.pdf",
                        3, 3, 3, [(1, 3, 1, 3)]))
    before = read_library()

    def scan(*flags):
        with pytest.raises(SystemExit) as e:
            pl.main(["scan", "--no-fingerprint", *flags])
        assert e.value.code in (0, None)
        pl._STORE = None
        return capsys.readouterr().out

    out = scan("--settle-duplicates", "--dry-run")
    assert "would set 1 certain duplicate(s) aside" in out and "dry run" in out
    assert read_library() == before
    out = scan("--settle-duplicates")
    assert "set 1 certain duplicate(s) aside" in out
    after = read_library()
    assert after[om1]["State"] == "duplicate"              # guessed; M3 is ready
    assert after[om1]["Notes"].endswith(f"duplicate of {m3}")
    assert after[m3]["State"] == before[m3]["State"]
