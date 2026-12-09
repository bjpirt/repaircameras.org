"""The edit page's "Published for this camera" strip: which records, their
thumbnails, and the links through to the compare page."""

import os
import re
import struct

import pytest

import process_library as pl
from conftest import make_row
from library_app import records, thumbs
from test_app_api import get_json, request


# -- which records ---------------------------------------------------------------

def test_published_for_camera_matches_make_and_model_loosely():
    this = make_row("me", "a.pdf", "guessed", Manufacturer="Olympus", Model="OM-10")
    rows = [this,
            make_row("p1", "b.pdf", "processed", Manufacturer="olympus", Model="OM10",
                     ArchiveUploaded="2026-02-01"),
            make_row("p2", "c.pdf", "corrected", Manufacturer="Olympus", Model="OM-10",
                     ArchiveUploaded="2026-01-01"),
            make_row("rdy", "d.pdf", "ready", Manufacturer="Olympus", Model="OM-10"),
            make_row("other", "e.pdf", "processed", Manufacturer="Olympus", Model="OM-1")]
    assert [r["FileID"] for r in records.published_for_camera(this, rows)] == ["p2", "p1"]


@pytest.mark.parametrize("model", ["Various", ""])
def test_no_camera_no_published(model):
    this = make_row("me", "a.pdf", "new", Manufacturer="Kodak", Model=model)
    rows = [this, make_row("p", "b.pdf", "processed", Manufacturer="Kodak", Model=model)]
    assert records.published_for_camera(this, rows) == []


def test_a_published_record_lists_the_others_not_itself():
    a = make_row("a", "a.pdf", "processed", Manufacturer="Leica", Model="M3")
    b = make_row("b", "b.pdf", "archived", Manufacturer="Leica", Model="M3")
    assert records.published_for_camera(a, [a, b]) == [b]


# -- thumbnails ------------------------------------------------------------------

def png_size(path):
    with open(path, "rb") as f:
        head = f.read(24)
    assert head[:8] == b"\x89PNG\r\n\x1a\n"
    return struct.unpack(">II", head[16:24])


def test_thumbnail_renders_once_then_comes_from_the_cache(app_library):
    row = next(r for r in pl.load_library() if r["FileID"] == "aaa000000007")
    path = thumbs.thumbnail(row)
    assert path == os.path.join(thumbs.THUMB_DIR, "aaa000000007.png")
    assert max(png_size(path)) == thumbs.WIDTH
    os.utime(path, (1, 1))
    assert thumbs.thumbnail(row) == path and os.path.getmtime(path) == 1   # not re-rendered
    assert os.listdir(thumbs.THUMB_DIR) == ["aaa000000007.png"]            # no temp left


def test_thumbnail_falls_back_to_the_staged_copy(app_library):
    from conftest import write_text_pdf
    row = make_row("gone", "s3/gone.pdf", "processed", OutputPath="cameras/x/staged.pdf")
    os.makedirs(os.path.join(pl.PROCESSED, "cameras/x"))
    write_text_pdf(os.path.join(pl.PROCESSED, "cameras/x/staged.pdf"), ["staged"])
    assert os.path.isfile(thumbs.thumbnail(row))


@pytest.mark.parametrize("raw, staged", [("s3/missing.pdf", ""),
                                         ("../outside.pdf", "../../outside.pdf")])
def test_no_pdf_no_thumbnail(app_library, raw, staged):
    with pytest.raises(thumbs.NoThumbnail):
        thumbs.thumbnail(make_row("x", raw, "processed", OutputPath=staged))


# -- over HTTP (see conftest.make_duplicate_pairs: aaa000000003 is now a Kodak
#    Retina IIIc, like the processed aaa000000007) ---------------------------------

@pytest.fixture
def base(dup_server):
    return dup_server[0]


def test_row_lists_published_for_its_camera(base):
    _, view = get_json(base, "/api/row/aaa000000003")
    assert [p["FileID"] for p in view["published"]] == ["aaa000000007"]
    _, view = get_json(base, "/api/row/aaa000000004")
    assert view["published"] == []


def test_thumb_route(base):
    status, ctype, body = request(base, "/thumb/aaa000000007")
    assert (status, ctype) == (200, "image/png") and body[:4] == b"\x89PNG"
    assert request(base, "/thumb/nope")[0] == 404
    os.unlink(os.path.join(pl.INCOMING, "s3/Leica-M3-Service.pdf"))
    assert request(base, "/thumb/aaa000000006")[0] == 404


# -- in the browser --------------------------------------------------------------

@pytest.mark.e2e
def test_edit_page_shows_published_thumbnails_linking_to_compare(page, base):
    from playwright.sync_api import expect
    page.goto(base + "/edit/aaa000000003?f.State=guessed")
    expect(page.locator("body[data-ready='1']")).to_have_count(1)
    thumb = page.locator("#published-list a.thumb")
    expect(thumb).to_have_count(1)
    expect(page.locator("#published-none")).to_be_hidden()
    expect(thumb.locator("img")).to_have_attribute("src", "/thumb/aaa000000007")
    page.wait_for_function(
        "document.querySelector('#published-list img')?.naturalWidth > 0")
    thumb.click()
    expect(page).to_have_url(re.compile(r"/compare/aaa000000003/aaa000000007\?f\.State=guessed"))

    page.goto(base + "/edit/aaa000000004")
    expect(page.locator("body[data-ready='1']")).to_have_count(1)
    expect(page.locator("#published-none")).to_be_visible()
    expect(page.locator("#published-list a")).to_have_count(0)
