"""pipeline/quality.py and `process --replace-poor` (pipeline/replace.py). The PDFs are
real, made with Pillow, as measuring them is what's under test; compressing just
copies the file, and the Internet Archive is test_pipeline's fake."""

import os
import shutil

import pytest
from PIL import Image, ImageDraw

import process_library as pl
from conftest import read_library
from pipeline import covers, quality, replace
from test_pipeline import ID, STEM, configured, ia, nikon, process, repo, save  # noqa: F401

INCHES = (4, 5)


def page(n, dpi, mirrored=False):
    """Page `n` of a made-up manual: bars whose places depend on the page."""
    image = Image.new("L", (INCHES[0] * dpi, INCHES[1] * dpi), "white")
    draw = ImageDraw.Draw(image)
    for bar in range(4):
        x, y = 0.3 + (n * 7 + bar * 5) % 5 / 2, 0.4 + bar * 1.1
        draw.rectangle([x * dpi, y * dpi, (x + 1) * dpi, (y + 0.6) * dpi], fill="black")
    return image.transpose(Image.FLIP_LEFT_RIGHT) if mirrored else image


def scan(path, dpi, pages=3, **kw):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    first, *rest = [page(n, dpi, **kw) for n in range(pages)]
    first.save(path, "PDF", resolution=dpi, save_all=True, append_images=rest)
    return path


def published(dpi=100, raw_dpi=200, pages=3, raw_pages=3, mirrored=False, **kw):
    """A published row with a staged copy and a raw file at these resolutions."""
    row = nikon("processed", **{"ArchiveId": ID, "OutputPath": f"cameras/Nikon/{STEM}.pdf",
                                "ArchiveUploaded": "2025-04-30", "ArchiveVerified": "2025-05-01"})
    row.update(kw)
    staged = scan(pl.resolve_output_path(row), dpi, pages)
    scan(os.path.join(pl.INCOMING, row["RawPath"]), raw_dpi, raw_pages, mirrored=mirrored)
    row["ArchiveSize"] = str(os.path.getsize(staged))
    return row


@pytest.fixture
def compressor(monkeypatch):
    """Stands in for pdfCompress; `calls` lists the files it was given."""
    calls = []

    def compress(exe, src, dst, opts=None, verbose=False):
        calls.append(src)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(src, dst)
        return os.path.getsize(dst)

    monkeypatch.setattr(pl, "find_pdfcompress", lambda: ("pdfcompress", ""))
    monkeypatch.setattr(pl, "compress_to", compress)
    return calls


def only_row():
    return read_library()["n1"]


# -- measuring --------------------------------------------------------------------------

def test_measures_a_scan(tmp_path):
    assert quality.measure(scan(str(tmp_path / "a.pdf"), 150)) == {
        "pages": 3, "dpi": 150, "width": 750}


@pytest.mark.parametrize("images, dpi", [
    ([(100, 20)], 100),                         # one image over the page
    ([(100, 5)] * 4, 100),                      # the same in strips
    ([(75, 20), (300, 20)], 300),               # a coarse background under a sharp mask
    ([(75, 20), (300, 2)], 75),                 # …but not under a small sharp picture
    ([(100, 4)], None),                         # a picture on a page of real text
    ([], None),
])
def test_a_page_is_as_sharp_as_what_covers_it(images, dpi):
    assert quality.page_dpi(images, area=20) == dpi


def test_sharper_compares_pixels_and_drawn_pages_win():
    coarse, fine = {"width": 800}, {"width": 1200}
    assert quality.sharper(fine, coarse, 1.25)
    assert not quality.sharper({"width": 900}, coarse, 1.25)
    assert quality.sharper({"width": None}, coarse, 1.25)
    assert not quality.sharper(fine, {"width": None}, 1.25)


def test_an_unreadable_pdf_says_so(tmp_path):
    bad = tmp_path / "bad.pdf"
    bad.write_text("not a pdf")
    with pytest.raises(quality.Unreadable):
        quality.measure(str(bad))


def test_difference_tells_scans_apart(tmp_path):
    low, high = scan(str(tmp_path / "l.pdf"), 100), scan(str(tmp_path / "h.pdf"), 200)
    other = scan(str(tmp_path / "o.pdf"), 200, mirrored=True)
    assert quality.difference(low, high, 3, 3) == ""
    assert "looks different" in quality.difference(low, other, 3, 3)
    assert quality.difference(low, high, 3, 4) == "3 pages published, 4 in the original"


# -- replacing --------------------------------------------------------------------------

def test_replaces_a_poor_copy(configured, ia, compressor, capsys):
    row = published()
    save(row)
    staged, old_size = pl.resolve_output_path(row), int(row["ArchiveSize"])
    cover = covers.cover_path(str(configured), row)
    with open(cover, "w") as fh:
        fh.write("old cover")

    assert process("--replace-poor") == 0
    assert "100 dpi -> 200 dpi, 3 pages" in capsys.readouterr().out
    assert ia.uploads == [ID]
    assert ia.items[ID]["files"][0]["name"] == f"{STEM}.pdf"
    now = only_row()
    assert quality.measure(staged)["dpi"] == 200
    assert now["ArchiveSize"] == str(os.path.getsize(staged)) != str(old_size)
    assert now["State"] == "processed" and now["ArchiveVerified"] == ""
    assert now["ArchiveUploaded"] > "2025-04-30"
    assert os.path.getsize(replace.old_copy(row)) == old_size
    assert not os.path.exists(replace.new_copy(row))
    with open(cover, "rb") as fh:
        assert fh.read(2) == b"\xff\xd8"           # a new picture

    process("--replace-poor")                       # and it isn't found again
    assert ia.uploads == [ID]
    assert "nothing to replace" in capsys.readouterr().out


@pytest.mark.parametrize("kw", [
    dict(dpi=150, raw_dpi=300),                     # readable already
    dict(dpi=100, raw_dpi=110),                     # nothing much to gain
])
def test_leaves_the_rest_alone(configured, ia, compressor, kw):
    save(published(**kw))
    assert process("--replace-poor") == 0
    assert not ia.uploads and not compressor


def test_below_dpi_looks_higher(configured, ia, compressor):
    save(published(dpi=150, raw_dpi=300))
    process("--replace-poor", "--below-dpi", "150")
    assert ia.uploads == [ID]


def test_dry_run_changes_nothing(configured, ia, compressor, capsys):
    row = published()
    save(row)
    process("--replace-poor", "--dry-run")
    assert STEM in capsys.readouterr().out
    assert not ia.uploads and not compressor and only_row() == row


@pytest.mark.parametrize("kw, why", [
    (dict(raw_pages=4), "3 pages published, 4 in the original"),
    (dict(mirrored=True), "looks different"),
])
def test_another_scan_needs_asking_for(configured, ia, compressor, capsys, kw, why):
    save(published(**kw))
    process("--replace-poor")
    assert why in capsys.readouterr().out
    assert not ia.uploads
    process("--replace-poor", "--different-scan", "--only", STEM)
    assert ia.uploads == [ID]


def test_different_scan_needs_only(configured, ia, compressor):
    save(published(raw_pages=4))
    assert process("--replace-poor", "--different-scan") == 1
    assert process("--below-dpi", "150") == 1
    assert not ia.uploads


def test_a_copy_no_better_once_compressed_is_dropped(configured, ia, compressor, monkeypatch, capsys):
    row = published()
    save(row)
    monkeypatch.setattr(pl, "compress_to", lambda exe, src, dst, *a, **k: scan(dst, 100))
    process("--replace-poor")
    assert "not better once compressed" in capsys.readouterr().out
    assert not ia.uploads and only_row() == row
    assert not os.path.exists(replace.new_copy(row))


def test_a_failed_upload_changes_nothing_and_resumes(configured, ia, compressor, monkeypatch):
    row = published()
    save(row)
    before = open(pl.resolve_output_path(row), "rb").read()

    def refuse(*args):
        raise RuntimeError("HTTP 500")
    with monkeypatch.context() as broken:
        broken.setattr(pl, "upload_to_archive", refuse)
        assert process("--replace-poor") == 1
    assert only_row() == row
    assert open(pl.resolve_output_path(row), "rb").read() == before

    assert process("--replace-poor") == 0
    assert ia.uploads == [ID] and len(compressor) == 1      # the copy made before is used


def test_a_spam_flag_stops_the_run(configured, ia, compressor, monkeypatch):
    other = published(FileID="n2", RawPath="m.pdf", ArchiveId="repaircameras-other",
                      OutputPath="cameras/Nikon/other.pdf")
    save(published(), other)
    tries = []

    def spam(path, identifier, metadata):
        tries.append(identifier)
        raise RuntimeError("upload appears to be spam")
    monkeypatch.setattr(pl, "upload_to_archive", spam)
    process("--replace-poor")
    assert len(tries) == 1


def test_skip_upload_only_makes_the_copy(configured, ia, compressor):
    row = published()
    save(row)
    process("--replace-poor", "--skip-upload")
    assert quality.measure(replace.new_copy(row))["dpi"] == 200
    assert not ia.uploads and only_row() == row


def test_limit_and_other_rows_are_left(configured, ia, compressor):
    other = published(FileID="n2", RawPath="m.pdf", ArchiveId="repaircameras-other",
                      OutputPath="cameras/Nikon/other.pdf")
    ready = {**nikon("ready", OutputPath="cameras/Nikon/ready.pdf"), "FileID": "n3", "RawPath": "r.pdf"}
    save(published(), other, ready)
    process("--replace-poor", "--limit", "1")
    assert len(ia.uploads) == 1
    assert read_library()["n3"]["State"] == "ready"


def test_a_misnamed_pdf_is_refused(configured, ia, compressor, capsys):
    save(published(OutputPath="cameras/Nikon/old-name.pdf"))
    assert process("--replace-poor") == 1
    assert "correct the row first" in capsys.readouterr().out
    assert not ia.uploads
