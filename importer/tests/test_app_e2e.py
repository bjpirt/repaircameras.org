"""End-to-end: the real pages in headless Chromium, against a tmp library.

Fewer and slower than the API tests — these cover the flows that live in the
browser's JavaScript: filtering, the live preview, and working through a list.

The sample library's guessed rows, in the default (filename) order:
  canon_camera_ae1.pdf (aaa000000003), minolta_x700.pdf (…04), olympus_om1.pdf (…05)
"""

import re
import sys

import pytest
from playwright.sync_api import expect

import process_library as pl
from conftest import read_library, write_page_results

pytestmark = pytest.mark.e2e

GUESSED = "?f.State=guessed"


@pytest.fixture
def base(app_server):
    return app_server[0]


def open_edit(page, base, file_id, query=GUESSED):
    page.goto(f"{base}/edit/{file_id}{query}")
    expect(page.locator("body[data-ready='1']")).to_have_count(1)


def test_table_search_filter_sort_and_open(page, base):
    page.goto(base + "/")
    rows = page.locator("#rows tr")
    expect(rows).to_have_count(9)

    page.fill("#search", "nikon")
    expect(rows).to_have_count(1)
    expect(page.locator("#rows tr td:first-child a")).to_have_text("s3/Nikon-F3-Repair.pdf")
    page.fill("#search", "")

    page.select_option("select[name='f.State']", "guessed")
    expect(rows).to_have_count(3)
    expect(page).to_have_url(re.compile(r"f\.State=guessed"))

    page.fill("input[name='f.Model']", "x-7")
    expect(rows).to_have_count(1)
    page.fill("input[name='f.Model']", "")

    page.click("#labels th[data-col='Model']")            # ascending by Model
    models = page.locator("#rows tr td:nth-child(7)")
    expect(models).to_have_text(["AE-1", "OM-1", "X-700"])
    page.click("#labels th[data-col='Model']")            # descending
    expect(models).to_have_text(["X-700", "OM-1", "AE-1"])

    page.click("#rows tr:first-child a")
    expect(page).to_have_url(re.compile(r"/edit/aaa000000004\?.*f\.State=guessed"))


def test_filter_survives_reload(page, base):
    page.goto(base + "/?f.State=ready")
    expect(page.locator("#rows tr")).to_have_count(1)
    expect(page.locator("select[name='f.State']")).to_have_value("ready")


def test_edit_preview_and_save(page, base):
    open_edit(page, base, "aaa000000003")
    expect(page.locator("#pdf")).to_have_attribute("src", "/pdf/aaa000000003")
    expect(page.locator("#f-Products")).to_have_value("(Canon, AE-1, film-cameras)")
    expect(page.locator("#preview dd[data-col='product']")).to_have_text(re.compile("Canon AE-1"))
    expect(page.locator("#filename")).to_have_text("found/canon_camera_ae1.pdf")  # path in raw-files/

    page.fill("#f-Products", "(Canon, AE-1 Program, film-cameras)")
    expect(page.locator("#preview dd[data-col='Title']")).to_have_text(
        "Canon AE-1 Program Service Manual")
    assert read_library()["aaa000000003"]["Products"] == "(Canon, AE-1, film-cameras)"   # preview doesn't save

    page.click("#save")
    expect(page.locator("#messages .saved")).to_have_text("Saved.")
    row = read_library()["aaa000000003"]
    assert (row["State"], row["Products"]) == ("guessed", "(Canon, AE-1 Program, film-cameras)")
    expect(page).to_have_url(re.compile(r"/edit/aaa000000003"))   # save stays put


def test_work_through_guessed_until_empty(page, base):
    open_edit(page, base, "aaa000000003")
    remaining = page.locator("#remaining")
    expect(remaining).to_have_text("3")

    page.click("#confirm")
    expect(page).to_have_url(re.compile(r"/edit/aaa000000004"))
    expect(remaining).to_have_text("2")

    page.click("#confirm")
    expect(page).to_have_url(re.compile(r"/edit/aaa000000005"))
    expect(remaining).to_have_text("1")

    page.click("#confirm")
    expect(page).to_have_url(re.compile(r"/\?f\.State=guessed$"))
    expect(page.locator("#rows tr")).to_have_count(0)

    states = {i: read_library()[i]["State"] for i in
              ("aaa000000003", "aaa000000004", "aaa000000005")}
    assert set(states.values()) == {"ready"}


def test_edit_page_steps_through_the_tables_list_without_fetching_every_record(page, base):
    page.goto(base + "/" + GUESSED + "&sort=Model&dir=desc")
    expect(page.locator("#rows tr")).to_have_count(3)
    fetched = []
    page.on("request", lambda r: fetched.append(r.url))
    page.click("#rows tr:first-child a")                    # X-700, then OM-1, then AE-1
    expect(page.locator("body[data-ready='1']")).to_have_count(1)
    expect(page.locator("#position")).to_have_text("1 of 3")
    page.click("#next")
    expect(page).to_have_url(re.compile(r"/edit/aaa000000005"))
    expect(page.locator("body[data-ready='1']")).to_have_count(1)
    page.click("#confirm")                                  # leaves the list, on to AE-1
    expect(page).to_have_url(re.compile(r"/edit/aaa000000003"))
    expect(page.locator("#position")).to_have_text("2 of 2")
    expect(page.locator("body[data-ready='1']")).to_have_count(1)
    assert not [u for u in fetched if u.endswith("/api/rows")]


def test_saving_drops_a_record_that_no_longer_matches(page, base):
    open_edit(page, base, "aaa000000003")
    expect(page.locator("#position")).to_have_text("1 of 3")
    page.select_option("#f-State", "later")
    page.click("#save")
    expect(page.locator("#messages .saved")).to_have_text("Saved.")
    expect(page.locator("#position")).to_have_text("not in list")
    expect(page.locator("#remaining")).to_have_text("2")


def test_a_record_about_no_product_is_shown_as_the_library(page, base):
    open_edit(page, base, "aaa000000003")
    page.fill("#f-Products", "")
    expect(page.locator("#preview dd[data-col='product']")).to_have_text(
        re.compile("No product: the Library"))
    expect(page.locator("#messages")).to_contain_text("put it in the Library")
    page.click("#confirm")
    expect(page.locator("#messages")).to_contain_text("Not saved")
    assert read_library()["aaa000000003"]["State"] == "guessed"


def test_later_parks_a_record_and_moves_on(page, base):
    open_edit(page, base, "aaa000000003")
    page.click("button[data-action='later']")
    expect(page).to_have_url(re.compile(r"/edit/aaa000000004"))
    expect(page.locator("#remaining")).to_have_text("2")
    assert read_library()["aaa000000003"]["State"] == "later"

    page.goto(f"{base}/?f.State=later")                    # and it's there to come back to
    expect(page.locator("#rows tr")).to_have_count(1)


def test_claude_suggests_out_of_scope_banner(page, base):
    open_edit(page, base, "aaa000000004")
    expect(page.locator("#banner")).to_be_visible()
    expect(page.locator("#banner-text")).to_contain_text("owner's manual")
    expect(page.locator("#banner-mark-error")).to_be_hidden()
    page.click("#banner-mark-out-of-scope")
    expect(page).to_have_url(re.compile(r"/edit/aaa000000005"))
    assert read_library()["aaa000000004"]["State"] == "out-of-scope"


def test_claude_suggests_error_banner(page, base):
    from library_store import LibraryStore
    import process_library as pl
    store = LibraryStore(pl.LIBRARY_PATH, pl.COLUMNS)
    rows = store.load()
    next(r for r in rows if r["FileID"] == "aaa000000004")["Notes"] = "claude: suggests error: unreadable"
    store.save(rows)
    open_edit(page, base, "aaa000000004")
    expect(page.locator("#banner-mark-out-of-scope")).to_be_hidden()
    page.click("#banner-mark-error")
    expect(page).to_have_url(re.compile(r"/edit/aaa000000005"))
    assert read_library()["aaa000000004"]["State"] == "error"


def test_no_banner_without_claude_note(page, base):
    open_edit(page, base, "aaa000000003")
    expect(page.locator("#banner")).to_be_hidden()


def test_processed_record_is_read_only(page, base):
    open_edit(page, base, "aaa000000007", query="")
    expect(page.locator("#readonly")).to_be_visible()
    expect(page.locator("#f-Products")).to_be_disabled()
    expect(page.locator("#confirm")).to_be_disabled()


def test_keyboard_shortcuts(page, base):
    open_edit(page, base, "aaa000000003")
    page.keyboard.press("Control+Enter")                  # confirm and move on
    expect(page).to_have_url(re.compile(r"/edit/aaa000000004"))
    assert read_library()["aaa000000003"]["State"] == "ready"
    expect(page.locator("body[data-ready='1']")).to_have_count(1)

    page.keyboard.press("Alt+ArrowDown")                  # next, no save
    expect(page).to_have_url(re.compile(r"/edit/aaa000000005"))
    expect(page.locator("body[data-ready='1']")).to_have_count(1)
    page.keyboard.press("Alt+ArrowUp")
    expect(page).to_have_url(re.compile(r"/edit/aaa000000004"))
    assert read_library()["aaa000000004"]["State"] == "guessed"

    expect(page.locator("body[data-ready='1']")).to_have_count(1)
    page.fill("#f-Notes", "checked by hand")
    page.keyboard.press("Control+s")
    expect(page.locator("#messages .saved")).to_have_text("Saved.")
    assert read_library()["aaa000000004"]["Notes"].startswith("checked by hand")


# -- suspected duplicates (see conftest.make_duplicate_pairs) ------------------

DUPS = "?f.DuplicateOf=yes"


def test_duplicates_filter_and_work_through_pairs(page, dup_server):
    base = dup_server[0]
    page.goto(base + "/" + DUPS)
    rows = page.locator("#rows tr")
    expect(rows).to_have_count(2)
    expect(page.locator("select[name='f.DuplicateOf']")).to_have_value("yes")

    # canon_camera_ae1.pdf sorts first; its suspect is the processed Retina.
    page.click("#rows tr:first-child a.dup")
    expect(page).to_have_url(re.compile(r"/compare/aaa000000003/aaa000000007\?f\.DuplicateOf=yes"))
    expect(page.locator("body[data-ready='1']")).to_have_count(1)
    expect(page.locator("#pdf-a")).to_have_attribute("src", "/pdf/aaa000000003#page=1")
    expect(page.locator("#keep-a")).to_be_disabled()       # can't set the processed one aside

    page.click("#page-next")                                # pages move together
    expect(page.locator("#pdf-b")).to_have_attribute("src", "/pdf/aaa000000007#page=2")
    page.fill("#offset", "1")
    page.dispatch_event("#offset", "change")
    expect(page.locator("#pdf-b")).to_have_attribute("src", "/pdf/aaa000000007#page=3")

    page.click("#keep-b")                                   # keep the published copy
    expect(page).to_have_url(re.compile(r"/compare/aaa000000005/aaa000000006"))
    assert read_library()["aaa000000003"]["State"] == "duplicate"

    expect(page.locator("body[data-ready='1']")).to_have_count(1)
    page.click("#distinct")
    expect(page).to_have_url(re.compile(r"/\?f\.DuplicateOf=yes$"))
    expect(rows).to_have_count(0)
    assert "not-dup: aaa000000006" in read_library()["aaa000000005"]["Notes"]


def test_edit_page_lists_suspected_duplicates(page, dup_server):
    base = dup_server[0]
    open_edit(page, base, "aaa000000005")
    expect(page.locator("#dups")).to_be_visible()
    page.click("#dup-list a")
    expect(page).to_have_url(re.compile(r"/compare/aaa000000005/aaa000000006\?f\.State=guessed"))


def test_no_duplicates_panel_without_suspects(page, base):
    open_edit(page, base, "aaa000000004")
    expect(page.locator("#dups")).to_be_hidden()


def test_compare_starts_at_matching_pages(page, dup_server):
    write_page_results(("contains", "s3/Leica-M3-Service.pdf", "found/olympus_om1.pdf",
                        3, 3, 2, [(1, 2, 2, 3)]))
    page.goto(dup_server[0] + "/compare/aaa000000005/aaa000000006")
    expect(page.locator("body[data-ready='1']")).to_have_count(1)
    expect(page.locator("#relation")).to_contain_text("contains, 2 pages match")
    expect(page.locator("#pdf-a")).to_have_attribute("src", "/pdf/aaa000000005#page=2")
    expect(page.locator("#pdf-b")).to_have_attribute("src", "/pdf/aaa000000006#page=1")
    expect(page.locator("#offset")).to_have_value("-1")


def test_duplicate_levels_in_table_filter_and_compare(page, dup_server):
    # The Leica pair is proved page by page; the Retina pair is metadata only.
    write_page_results(("identical", "s3/Leica-M3-Service.pdf", "found/olympus_om1.pdf",
                        3, 3, 3, [(1, 3, 1, 3)]))
    base = dup_server[0]
    page.goto(base + "/" + DUPS)
    expect(page.locator("#rows tr[data-id='aaa000000005'] .level")).to_have_text("certain")
    expect(page.locator("#rows tr[data-id='aaa000000003'] .level")).to_have_text("possible")

    page.select_option("select[name='f.DuplicateOf']", "certain")
    expect(page.locator("#rows tr")).to_have_count(1)
    page.click("#rows tr:first-child a.dup")
    expect(page.locator("body[data-ready='1']")).to_have_count(1)
    expect(page.locator("#confidence")).to_contain_text("certain")
    expect(page.locator("#confidence")).to_contain_text("3 of 3 pages match in order")


def test_author_override_in_preview_and_saved(page, base):
    open_edit(page, base, "aaa000000003")
    expect(page.locator("#preview dd[data-col='Author']")).to_have_text("Canon")
    page.fill("#f-AuthorOverride", "Mel Parker Jones")
    expect(page.locator("#preview dd[data-col='Author']")).to_have_text("Mel Parker Jones")
    page.click("#save")
    expect(page.locator("#messages .saved")).to_have_text("Saved.")
    assert read_library()["aaa000000003"]["Author"] == "Mel Parker Jones"


def test_title_override_in_preview_and_saved(page, base):
    open_edit(page, base, "aaa000000003")
    page.fill("#f-TitleOverride", "Canon F-1 Manual (Japanese)")
    expect(page.locator("#preview dd[data-col='Title']")).to_have_text("Canon F-1 Manual (Japanese)")
    page.fill("#f-DescriptionOverride", "Japanese edition")
    expect(page.locator("#preview dd[data-col='Description']")).to_have_text("Japanese edition")
    page.click("#save")
    expect(page.locator("#messages .saved")).to_have_text("Saved.")
    row = read_library()["aaa000000003"]
    assert (row["Title"], row["Description"]) == ("Canon F-1 Manual (Japanese)", "Japanese edition")


def test_title_field_shows_the_title_without_making_it_an_override(page, base):
    open_edit(page, base, "aaa000000003")
    title = page.locator("#f-TitleOverride")
    expect(title).to_have_value("Canon AE-1 Service Manual")
    expect(page.locator("#f-DescriptionOverride")).to_have_value(
        re.compile(r"Canon AE-1"))
    page.fill("#f-Products", "(Canon, A-1, film-cameras)")       # untouched: it follows the keys
    expect(title).to_have_value("Canon A-1 Service Manual")
    page.click("#save")
    expect(page.locator("#messages .saved")).to_have_text("Saved.")
    row = read_library()["aaa000000003"]
    assert (row["Title"], row["TitleOverride"]) == ("Canon A-1 Service Manual", "")


def test_filename_field_follows_the_title_until_edited(page, base):
    open_edit(page, base, "aaa000000003")
    filename = page.locator("#f-NewFilename")
    expect(filename).to_have_value("canon-ae-1-service-manual")
    page.fill("#f-TitleOverride", "Canon AE-1 Manual (Japanese)")
    expect(filename).to_have_value("canon-ae-1-manual-japanese")      # untouched: follows
    page.click("#save")
    expect(page.locator("#messages .saved")).to_have_text("Saved.")
    row = read_library()["aaa000000003"]
    assert row["NewFilename"] == ""
    assert row["OutputPath"].endswith("/canon-ae-1-manual-japanese.pdf")
    open_edit(page, base, "aaa000000003")
    page.fill("#f-NewFilename", "Canon-AE-1-Manual-Japanese.pdf")      # same name: no override
    page.click("#save")
    expect(page.locator("#messages .saved")).to_have_text("Saved.")
    assert read_library()["aaa000000003"]["NewFilename"] == ""
    open_edit(page, base, "aaa000000003")
    page.fill("#f-NewFilename", "canon-ae1-jp")
    expect(page.locator("#preview dd[data-col='OutputPath']")).to_contain_text("canon-ae1-jp.pdf")
    page.click("#save")
    expect(page.locator("#messages .saved")).to_have_text("Saved.")
    row = read_library()["aaa000000003"]
    assert row["NewFilename"] == "canon-ae1-jp" and row["OutputPath"].endswith("/canon-ae1-jp.pdf")


def test_editing_the_title_back_to_the_generated_one_saves_no_override(page, base):
    open_edit(page, base, "aaa000000003")
    page.fill("#f-TitleOverride", "Something else")
    page.fill("#f-TitleOverride", "Canon AE-1 Service Manual")
    page.click("#save")
    expect(page.locator("#messages .saved")).to_have_text("Saved.")
    assert read_library()["aaa000000003"]["TitleOverride"] == ""


def test_issue_and_lesson_fields_only_for_their_doc_types(page, base):
    open_edit(page, base, "aaa000000003")              # a service manual
    for field in ("Series", "IssueDate", "Lesson", "LessonPart", "LessonTitle"):
        expect(page.locator(f"#f-{field}")).to_be_hidden()
        expect(page.locator(f"label[for='f-{field}']")).to_be_hidden()
    page.select_option("#f-DocType", "article")
    expect(page.locator("#f-Series")).to_be_visible()
    page.select_option("#f-DocType", "issue")
    expect(page.locator("#f-Series")).to_be_visible()
    expect(page.locator("#f-IssueDate")).to_be_visible()
    expect(page.locator("#f-Lesson")).to_be_hidden()
    page.fill("#f-IssueDate", "1976-05")
    page.select_option("#f-DocType", "lesson")
    page.select_option("#f-Series", "national-camera")
    expect(page.locator("#f-Series")).to_have_value("national-camera")
    expect(page.locator("#f-Lesson")).to_be_visible()
    expect(page.locator("#f-IssueDate")).to_be_visible()   # it has a value: kept to clear


def test_dropdown_back_to_all_clears_that_filter(page, base):
    page.goto(base + "/")
    rows = page.locator("#rows tr")
    page.select_option("select[name='f.State']", "new")
    expect(rows).to_have_count(3)
    page.select_option("select[name='f.ProductType']", "film-cameras")
    expect(rows).to_have_count(2)
    page.select_option("select[name='f.ProductType']", "")    # "all"
    expect(rows).to_have_count(3)
    expect(page).not_to_have_url(re.compile(r"f\.ProductType"))


def test_retired_product_type_is_still_filterable(page, base):
    store = pl.LibraryStore(pl.LIBRARY_PATH, pl.COLUMNS)
    rows = store.load()
    next(r for r in rows if r["FileID"] == "aaa000000001")["Products"] = "(Nikon, F3, accessories)"
    store.save(rows)
    pl._STORE = None
    page.goto(base + "/")
    page.select_option("select[name='f.ProductType']", "accessories")
    expect(page.locator("#rows tr")).to_have_count(1)


# -- Process Files and Reopen ------------------------------------------------------

def test_process_files_shows_status_then_log_then_result(page, app_server):
    from conftest import fake_commands
    base, server = app_server
    server.job.commands = fake_commands(
        "import time\n"
        "print('@@status {\"text\": \"Uploading 1 of 2: a.pdf — compressing\"}', flush=True)\n"
        "print('  tag  a.pdf', flush=True)\n"
        "time.sleep(1.5)\n"
        "print('@@status {\"text\": \"Finished\"}', flush=True)\n"
        "print('process: now 0 ready', flush=True)\n")
    page.goto(base + "/")
    expect(page.locator("#process")).to_be_hidden()
    page.click("#process-start")
    expect(page.locator("#process")).to_be_visible()
    expect(page.locator("#process-status")).to_have_text("Uploading 1 of 2: a.pdf — compressing")
    expect(page.locator("#process-start")).to_have_text("Show progress")
    expect(page.locator("#process-stop")).to_be_visible()
    expect(page.locator("#process-result")).to_have_text("Finished.", timeout=10000)
    expect(page.locator("#process-status")).to_have_text("Finished")
    expect(page.locator("#process-log")).to_have_text(re.compile(r"tag  a\.pdf\s+process: now 0 ready"))
    expect(page.locator("#process-stop")).to_be_hidden()
    expect(page.locator("#process-start")).to_have_text("Process files")


def test_scan_runs_on_its_own_and_holds_back_process(page, app_server):
    base, server = app_server
    server.job.commands = {
        "scan": [sys.executable, "-c",
                 "import time\n"
                 "print('@@status {\"text\": \"Scanning raw-files/ 1 of 3: a.pdf\"}', flush=True)\n"
                 "time.sleep(1.5)\n"
                 "print('scan: 1 added', flush=True)\n"],
        "process": [sys.executable, "-c", "print('should not run')"],
    }
    page.goto(base + "/")
    expect(page.locator("#scan-start")).to_have_text("Scan for new files")
    page.click("#scan-start")
    expect(page.locator("#process-title")).to_have_text("Scan for new files")
    expect(page.locator("#process-status")).to_have_text("Scanning raw-files/ 1 of 3: a.pdf")
    expect(page.locator("#scan-start")).to_have_text("Show progress")
    expect(page.locator("#process-start")).to_be_disabled()
    expect(page.locator("#process-result")).to_have_text("Finished.", timeout=10000)
    expect(page.locator("#process-log")).to_have_text(re.compile(r"scan: 1 added"))
    expect(page.locator("#scan-start")).to_have_text("Scan for new files")
    expect(page.locator("#process-start")).to_be_enabled()


def test_process_run_survives_a_reload_and_can_be_stopped(page, app_server):
    from conftest import fake_commands
    base, server = app_server
    server.job.commands = fake_commands(
        "import time\n"
        "print('@@status {\"text\": \"Checking IA for thumbnails\"}', flush=True)\n"
        "time.sleep(30)\n")
    page.goto(base + "/")
    page.click("#process-start")
    expect(page.locator("#process-status")).to_have_text("Checking IA for thumbnails")
    page.click("#process-close")
    expect(page.locator("#process")).to_be_hidden()
    page.reload()
    page.click("#process-start")                 # mid-run, the button shows the run
    expect(page.locator("#process-status")).to_have_text("Checking IA for thumbnails")
    page.click("#process-stop")
    expect(page.locator("#process-result")).to_have_text(re.compile(r"Stopped"), timeout=10000)


def test_reopen_a_record_on_the_archive(page, base):
    open_edit(page, base, "aaa000000007", "")
    expect(page.locator("#readonly")).to_be_visible()
    expect(page.locator("#readonly-state")).to_have_text("processed")
    expect(page.locator("#f-Products")).to_be_disabled()
    before = read_library()["aaa000000007"]
    page.click("#reopen")
    expect(page.locator("#readonly")).to_be_hidden()
    expect(page.locator("#correcting")).to_be_visible()
    expect(page.locator("#f-TitleOverride")).to_have_value("Kodak Retina IIIc Parts List")
    expect(page.locator("#f-DescriptionOverride")).to_have_value(
        "Parts List for the Kodak Retina IIIc")
    expect(page.locator("#f-TitleOverride")).to_be_enabled()
    expect(page.locator("button[data-action='later']")).to_be_disabled()
    expect(page.locator("#f-State")).to_be_disabled()
    assert read_library()["aaa000000007"] == before            # Reopen saves nothing
    page.fill("#f-TitleOverride", "Kodak Retina IIIc Parts List (German)")
    page.click("#save")
    expect(page.locator("#messages .saved")).to_have_text("Saved.")
    expect(page.locator("#corrected")).to_be_visible()
    expect(page.locator("#returns-to")).to_have_text("processed")
    expect(page.locator("#f-State")).to_have_value("corrected")
    row = read_library()["aaa000000007"]
    assert (row["State"], row["Title"]) == ("corrected", "Kodak Retina IIIc Parts List (German)")
    assert (row["Description"], row["DescriptionOverride"]) == \
        ("Parts List for the Kodak Retina IIIc", "")          # untouched: no override
    assert row["ArchiveId"]


def test_withdraw_and_restore_a_processed_record(page, base):
    open_edit(page, base, "aaa000000007", "")
    page.once("dialog", lambda d: d.accept("replaced by a better scan"))
    page.click("#withdraw")
    expect(page.locator("#messages .saved")).to_have_text("Withdrawn.")
    expect(page.locator("#withdrawn")).to_be_visible()
    expect(page.locator("#readonly")).to_be_hidden()
    expect(page.locator("#f-Products")).to_be_disabled()
    row = read_library()["aaa000000007"]
    assert row["State"] == "withdrawn"
    assert row["Notes"].endswith("withdrawn: replaced by a better scan")
    page.click("#restore")
    expect(page.locator("#messages .saved")).to_have_text("Restored.")
    expect(page.locator("#readonly")).to_be_visible()
    expect(page.locator("#withdraw")).to_be_visible()
    assert read_library()["aaa000000007"]["State"] == "processed"


def test_withdrawing_needs_a_reason(page, base):
    open_edit(page, base, "aaa000000007", "")
    before = read_library()["aaa000000007"]
    page.once("dialog", lambda d: d.dismiss())
    page.click("#withdraw")
    expect(page.locator("#withdrawn")).to_be_hidden()
    assert read_library()["aaa000000007"] == before


def test_link_to_the_item_on_the_archive(page, base):
    open_edit(page, base, "aaa000000007", "")
    link = page.locator("#archive-link")
    expect(link).to_be_visible()
    expect(link).to_have_attribute(
        "href", "https://archive.org/details/repaircameras-kodak-retina-iiic-parts-list")
    open_edit(page, base, "aaa000000003", "")             # not uploaded: no link
    expect(page.locator("#archive-link")).to_be_hidden()


def test_cancelling_a_reopen_changes_nothing(page, base):
    open_edit(page, base, "aaa000000007", "")
    before = read_library()["aaa000000007"]
    page.click("#reopen")
    page.fill("#f-TitleOverride", "Not wanted")
    page.click("#cancel-correction")
    expect(page.locator("#readonly")).to_be_visible()
    expect(page.locator("#f-TitleOverride")).to_have_value("Kodak Retina IIIc Parts List")
    expect(page.locator("#f-TitleOverride")).to_be_disabled()
    assert read_library()["aaa000000007"] == before


def test_state_dropdown_offers_no_pipeline_states(page, base):
    open_edit(page, base, "aaa000000003", "")
    options = page.locator("#f-State option").all_inner_texts()
    assert "guessed" in options and "ready" in options
    assert not {"uploaded", "archived", "processed", "corrected"} & set(options)


def test_products_preview_and_confirm_fill_it(page, base, tmp_path):
    import json
    from pipeline import config
    root = tmp_path / "repo"
    (root / "data/makes").mkdir(parents=True)
    (root / "data/makes/canon.md").write_text("---\nname: Canon\n---\n")
    (root / "data/products/canon").mkdir(parents=True)
    (root / "data/products/canon/ae-1.md").write_text(
        "---\nmodel: AE-1\nproductType: film-cameras\n---\n")
    with open(config.CONFIG_PATH, "w") as fh:
        json.dump({"repo_path": str(root)}, fh)

    open_edit(page, base, "aaa000000003")
    products = page.locator("#preview dd[data-col='Products']")
    expect(products).to_contain_text("canon/ae-1")
    expect(products.locator("select.retype")).to_have_value("film-cameras")
    page.fill("#f-Products", "(Canon, AE-1 Program, film-cameras)")
    expect(products).to_contain_text("(Canon, AE-1 Program, film-cameras)")
    expect(products).to_contain_text("new: made when you confirm")
    page.fill("#f-Products", "(Canon, AE-1, film-cameras)")
    expect(products).not_to_contain_text("program")
    page.click("#confirm")
    expect(page).to_have_url(re.compile(r"/edit/aaa000000004"))                  # saved, moved on
    assert read_library()["aaa000000003"]["Products"] == "canon/ae-1"


def test_adding_a_product_and_changing_its_type(page, base, tmp_path):
    import json
    from pipeline import config
    root = tmp_path / "repo"
    (root / "data/makes").mkdir(parents=True)
    (root / "data/makes/nikon.md").write_text("---\nname: Nikon\n---\n")
    (root / "data/products/nikon").mkdir(parents=True)
    (root / "data/products/nikon/f3.md").write_text(
        "---\nmodel: F3\nproductType: film-cameras\n---\n")
    with open(config.CONFIG_PATH, "w") as fh:
        json.dump({"repo_path": str(root)}, fh)

    open_edit(page, base, "aaa000000003")
    page.click("#add-product summary")
    page.fill("#ap-make", "Nikon")
    page.fill("#ap-model", "MD-4")
    page.select_option("#ap-type", "camera-accessories")
    page.click("#ap-related")
    expect(page.locator("#f-RelatedProducts")).to_have_value("nikon/md-4")
    assert "productType: camera-accessories" in \
        (root / "data/products/nikon/md-4.md").read_text()

    related = page.locator("#preview dd[data-col='RelatedProducts'] select.retype")
    expect(related).to_have_value("camera-accessories")
    page.once("dialog", lambda d: d.accept())
    related.select_option("film-cameras")
    record = root / "data/products/nikon/md-4.md"
    for _ in range(50):                        # written once the dialog's answered
        if "productType: film-cameras" in record.read_text():
            break
        page.wait_for_timeout(100)
    assert "productType: film-cameras" in record.read_text()


def nikon_checkout(tmp_path):
    import json
    from pipeline import config
    root = tmp_path / "repo"
    (root / "data/makes").mkdir(parents=True)
    (root / "data/makes/nikon.md").write_text("---\nname: Nikon\n---\n")
    (root / "data/products/nikon").mkdir(parents=True)
    (root / "data/products/nikon/f3.md").write_text(
        "---\nmodel: F3\nproductType: film-cameras\nstyles:\n  - slr\n---\n")
    with open(config.CONFIG_PATH, "w") as fh:
        json.dump({"repo_path": str(root)}, fh)
    return root / "data/products/nikon"


def test_adding_a_lens_with_its_specs(page, base, tmp_path):
    products = nikon_checkout(tmp_path)
    open_edit(page, base, "aaa000000003")
    page.click("#add-product summary")
    page.fill("#ap-make", "Nikon")
    page.fill("#ap-model", "Zoom")
    page.select_option("#ap-type", "film-cameras")
    specs = page.locator("#ap-specs")
    expect(specs.get_by_label("Add a film")).to_be_visible()
    expect(specs.get_by_label("Focal length")).to_have_count(0)
    page.select_option("#ap-type", "lenses")
    expect(specs.get_by_label("Add a film")).to_have_count(0)
    specs.get_by_label("Add a style").select_option("macro")
    specs.get_by_label("Add a style").select_option("zoom")
    specs.get_by_role("button", name="Macro").click()                       # and off again
    specs.get_by_label("Add a lens mount").select_option("nikon-f")
    specs.get_by_label("Focal length").fill("70-210")
    specs.get_by_label("Maximum aperture").fill("4")
    page.click("#ap-related")
    expect(page.locator("#f-RelatedProducts")).to_have_value("nikon/zoom")
    assert (products / "zoom.md").read_text() == (
        "---\nmodel: Zoom\nproductType: lenses\nstyles:\n  - zoom\nmounts:\n  - nikon-f\n"
        "focalLength:\n  min: 70\n  max: 210\nmaxAperture: 4\n---\n\n\n")
    expect(page.locator("#preview dd[data-col='RelatedProducts']")).to_contain_text(
        "Zoom · Nikon F · 70-210mm · f/4")
    expect(specs.get_by_label("Focal length")).to_have_value("")             # ready for the next


def test_editing_a_products_specs(page, base, tmp_path):
    products = nikon_checkout(tmp_path)
    f3 = products / "f3.md"
    f3.write_text(f3.read_text().replace(
        "\n---\n", "\nspecsChecked:\n  film: \"unsure: 35mm?\"\n---\n", 1))
    open_edit(page, base, "aaa000000003")
    before = read_library()["aaa000000003"]
    page.fill("#f-Products", "nikon/f3")
    shown = page.locator("#preview dd[data-col='Products']")
    expect(shown).to_contain_text("SLR")
    shown.get_by_role("button", name="Edit").click()
    dialog = page.locator("#specs-dialog")
    expect(dialog).to_contain_text("nikon/f3 (film-cameras)")
    expect(dialog).to_contain_text("Film is blank after checking (unsure: 35mm?)")
    dialog.get_by_label("Add a film").select_option("35mm")
    page.keyboard.press("Control+Enter")                 # saves the specs, not the record
    expect(dialog).to_be_hidden()
    expect(shown).to_contain_text("SLR · 35mm / 135")
    assert "styles:\n  - slr\nfilm:\n  - 35mm\n" in (products / "f3.md").read_text()
    assert read_library()["aaa000000003"] == before

    # Changing its type says what that takes off
    asked = []
    page.once("dialog", lambda d: (asked.append(d.message), d.accept()))
    shown.locator("select.retype").select_option("lenses")
    expect(shown).to_contain_text("no style, film or mount yet")
    assert "lose what that type doesn't have: SLR, 35mm / 135." in asked[0]
    assert (products / "f3.md").read_text() == "---\nmodel: F3\nproductType: lenses\n---\n"

    # A mistake stays in the dialog to be put right
    shown.get_by_role("button", name="Edit").click()
    dialog.get_by_label("Focal length").fill("long")
    dialog.get_by_role("button", name="Save").click()
    expect(dialog.locator("#specs-error")).to_contain_text("focal length 'long'")
    dialog.get_by_role("button", name="Cancel").click()
    expect(dialog).to_be_hidden()
    assert "focalLength" not in (products / "f3.md").read_text()
