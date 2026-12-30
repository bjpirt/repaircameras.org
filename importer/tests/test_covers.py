"""pipeline/covers.py: a picture of each published document's first page. The PDFs
are real, made with Pillow, as rendering them is what's under test."""

import os

import pytest
from PIL import Image

import process_library as pl
from conftest import read_library
from pipeline import covers
from test_pipeline import ID, STEM, configured, nikon, process, repo, save  # noqa: F401


def published(state="processed", **kw):
    return nikon(state, **{"ArchiveId": ID, "OutputPath": f"cameras/Nikon/{STEM}.pdf", **kw})


def write_pdf(path, size=(850, 1100), colour="red"):
    """Two pages, the second another colour, so the wrong page would show."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    Image.new("RGB", size, colour).save(
        path, "PDF", save_all=True, append_images=[Image.new("RGB", size, "blue")])


@pytest.fixture
def cover(configured):  # noqa: F811
    return configured / covers.COVERS_SUBDIR / f"{STEM}.jpg"


def test_makes_a_cover_from_the_first_page(configured, cover, capsys):  # noqa: F811
    row = published()
    save(row)
    write_pdf(pl.resolve_output_path(row))
    before = open(pl.LIBRARY_PATH, "rb").read()
    assert process("--covers") == 0
    with Image.open(cover) as image:
        assert (image.format, image.size) == ("JPEG", (covers.WIDTH, 776))
        red, _, blue = image.getpixel((300, 300))
        assert red > 200 and blue < 60
    assert "made 1, 0 failed" in capsys.readouterr().out
    assert open(pl.LIBRARY_PATH, "rb").read() == before
    assert not os.path.isdir(pl.BACKUP_DIR) or not os.listdir(pl.BACKUP_DIR)
    assert sorted(os.listdir(cover.parent)) == [cover.name]


def test_keeps_the_covers_there_are(configured, cover, capsys):  # noqa: F811
    row = published()
    save(row)
    write_pdf(pl.resolve_output_path(row))
    cover.parent.mkdir()
    cover.write_bytes(b"mine")
    assert process("--covers") == 0
    assert cover.read_bytes() == b"mine"
    assert "every published document has one" in capsys.readouterr().out


@pytest.mark.parametrize("state,made", [("corrected", True), ("archived", False), ("withdrawn", False)])
def test_only_documents_on_the_site_get_one(configured, cover, state, made):  # noqa: F811
    row = published(state)
    save(row)
    write_pdf(pl.resolve_output_path(row))
    process("--covers")
    assert cover.exists() is made


def test_reads_the_pdfs_of_another_checkout(configured, cover, tmp_path):  # noqa: F811
    save(published())
    pdf = tmp_path / "other" / "cameras/Nikon" / f"{STEM}.pdf"
    write_pdf(str(pdf))
    before = pdf.read_bytes()
    assert process("--covers", "--pdfs", str(tmp_path / "other")) == 0
    assert cover.exists() and pdf.read_bytes() == before


def test_reports_what_it_cant_make_and_carries_on(configured, cover, capsys):  # noqa: F811
    good, bad, gone = published(), published(), published()
    for row, stem in (bad, "broken"), (gone, "gone"):
        row.update(FileID=stem, ArchiveId=f"repaircameras-{stem}", OutputPath=f"cameras/Nikon/{stem}.pdf")
    save(good, bad, gone)
    write_pdf(pl.resolve_output_path(good))
    with open(pl.resolve_output_path(bad), "wb") as fh:
        fh.write(b"not a pdf")
    assert process("--covers") == 1
    out = capsys.readouterr().out
    assert "FAILED broken" in out and "made 1, 1 failed, 1 have no staged copy" in out
    assert [p.name for p in cover.parent.iterdir()] == [cover.name]


def test_a_dry_run_makes_none(configured, cover, capsys):  # noqa: F811
    row = published()
    save(row)
    write_pdf(pl.resolve_output_path(row))
    assert process("--covers", "--dry-run") == 0
    assert "would make 1" in capsys.readouterr().out and not cover.parent.exists()


def test_a_full_run_makes_them_too(configured, cover, capsys):  # noqa: F811
    row = published()
    save(row)
    write_pdf(pl.resolve_output_path(row))
    assert process("--skip-upload") == 0
    assert cover.exists() and "no cover" not in capsys.readouterr().out
    assert read_library()["n1"]["State"] == "processed"


def test_a_published_row_without_one_is_reported(configured, capsys):  # noqa: F811
    save(published())
    process("--skip-upload")
    assert f"no cover site/_data/covers/{STEM}.jpg" in capsys.readouterr().out


def test_pdfs_goes_with_covers(configured, tmp_path, capsys):  # noqa: F811
    save(published())
    assert process("--pdfs", str(tmp_path)) == 1
    assert "--pdfs goes with --covers" in capsys.readouterr().out
    assert process("--covers", "--pdfs", str(tmp_path / "nowhere")) == 1
