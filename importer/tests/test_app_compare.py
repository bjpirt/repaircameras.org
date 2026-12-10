"""Settling suspected duplicates: library_app.compare directly, then over HTTP.

The pairs (see conftest.make_duplicate_pairs):
  aaa000000003 (guessed) ~ aaa000000007 (processed)
  aaa000000005 (guessed) ~ aaa000000006 (ready)
"""

import pytest

from conftest import read_library, write_page_results
from library_app import compare, records
from test_app_api import get_json, post_json, request


def decide(a, b, decision):
    return compare.save_decision(a, b, decision)


# -- the rules ------------------------------------------------------------------

def test_view(dup_library):
    _store, rows = records.open_library()
    view = compare.view(rows, "aaa000000003", "aaa000000007")
    assert view["a"]["row"]["DuplicateOf"] == "aaa000000007"
    assert (view["a"]["can_set_aside"], view["b"]["can_set_aside"]) == (True, False)


def test_keep_one_sets_the_other_aside(dup_library):
    decide("aaa000000005", "aaa000000006", "keep-a")
    lib = read_library()
    assert lib["aaa000000006"]["State"] == "duplicate"
    assert lib["aaa000000006"]["Notes"].endswith("duplicate of aaa000000005")
    assert lib["aaa000000005"]["State"] == "guessed"
    assert lib["aaa000000005"]["DuplicateOf"] == ""        # its twin is set aside now


def test_keep_processed_sets_new_scan_aside(dup_library):
    decide("aaa000000003", "aaa000000007", "keep-b")
    lib = read_library()
    assert lib["aaa000000003"]["State"] == "duplicate"
    assert lib["aaa000000003"]["Notes"] == "duplicate of aaa000000007"
    assert lib["aaa000000003"]["DuplicateOf"] == ""        # off the duplicates list
    assert lib["aaa000000007"]["State"] == "processed"


def test_processed_record_is_never_set_aside(dup_library):
    before = read_library()
    with pytest.raises(records.EditError) as e:
        decide("aaa000000003", "aaa000000007", "keep-a")
    assert e.value.status == 409
    assert read_library() == before


def test_not_duplicates(dup_library):
    decide("aaa000000003", "aaa000000007", "distinct")
    lib = read_library()
    assert lib["aaa000000003"]["Notes"] == "not-dup: aaa000000007"
    assert lib["aaa000000007"]["Notes"] == ""               # processed: untouched
    assert lib["aaa000000003"]["DuplicateOf"] == ""
    assert lib["aaa000000003"]["State"] == "guessed"


def test_bad_decisions(dup_library):
    with pytest.raises(records.EditError):
        decide("aaa000000003", "aaa000000007", "both")
    with pytest.raises(records.EditError):
        decide("aaa000000003", "aaa000000003", "keep-a")
    with pytest.raises(records.EditError) as e:
        decide("aaa000000003", "nope", "keep-a")
    assert e.value.status == 404


def test_edit_save_refreshes_suggestions(dup_library):
    records.save_edit("aaa000000005", {"Products": "(Leica, M2, film-cameras)"}, "save")
    assert read_library()["aaa000000005"]["DuplicateOf"] == ""


# -- over HTTP ------------------------------------------------------------------

@pytest.fixture
def base(dup_server):
    return dup_server[0]


def test_compare_page(base):
    status, ctype, body = request(base, "/compare/aaa000000003/aaa000000007")
    assert status == 200 and ctype.startswith("text/html") and b"compare.js" in body
    assert request(base, "/compare/aaa000000003/nope")[0] == 404


def test_api_compare_and_decide(base):
    status, view = get_json(base, "/api/compare/aaa000000005/aaa000000006")
    assert status == 200 and view["b"]["row"]["Products"] == "(Leica, M3, film-cameras)"
    status, view = post_json(base, "/api/compare/aaa000000005/aaa000000006",
                             {"decision": "keep-a"})
    assert status == 200 and view["b"]["row"]["State"] == "duplicate"
    assert post_json(base, "/api/compare/aaa000000003/aaa000000007",
                     {"decision": "keep-a"})[0] == 409
    assert post_json(base, "/api/compare/aaa000000003/aaa000000007",
                     {"decision": "?"})[0] == 400


def test_row_lists_its_suspected_duplicates(base):
    _, view = get_json(base, "/api/row/aaa000000003")
    assert [d["FileID"] for d in view["duplicates"]] == ["aaa000000007"]
    assert view["duplicates"][0]["State"] == "processed"
    _, rows = get_json(base, "/api/rows")
    assert {r["FileID"] for r in rows if r["DuplicateOf"]} == {"aaa000000003", "aaa000000005"}


def test_compare_reports_page_relation(base):
    write_page_results(("contains", "s3/Leica-M3-Service.pdf", "found/olympus_om1.pdf",
                        3, 3, 2, [(1, 2, 2, 3)]))
    _, view = get_json(base, "/api/compare/aaa000000005/aaa000000006")
    assert view["pages"]["verdict"] == "contains"
    assert view["pages"]["runs"] == [{"from": 2, "to": 3, "other_from": 1, "other_to": 2}]
    _, view = get_json(base, "/api/compare/aaa000000003/aaa000000007")
    assert view["pages"] is None


def test_levels_in_rows_row_and_compare(base):
    # No page evidence yet: make + model + pages only.
    _, rows = get_json(base, "/api/rows")
    levels = {r["FileID"]: r["DuplicateLevels"] for r in rows}
    assert levels["aaa000000003"] == {"aaa000000007": "possible"}
    assert levels["aaa000000004"] == {}
    _, view = get_json(base, "/api/compare/aaa000000005/aaa000000006")
    assert view["confidence"]["level"] == "possible"
    assert "no page-by-page evidence" in view["confidence"]["reason"]

    write_page_results(("identical", "s3/Leica-M3-Service.pdf", "found/olympus_om1.pdf",
                        3, 3, 3, [(1, 3, 1, 3)]))
    _, view = get_json(base, "/api/compare/aaa000000005/aaa000000006")
    assert view["confidence"] == {"level": "certain",
                                  "reason": "same scan: 3 of 3 pages match in order"}
    _, row = get_json(base, "/api/row/aaa000000005")
    assert (row["duplicates"][0]["level"], row["duplicates"][0]["FileID"]) == \
        ("certain", "aaa000000006")
    _, rows = get_json(base, "/api/rows")
    assert {r["FileID"]: r["DuplicateLevels"] for r in rows}["aaa000000005"] == \
        {"aaa000000006": "certain"}
