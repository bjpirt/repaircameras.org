"""compress_to: hands pdfcompress a path it can't misread."""

import os
import shutil
import stat
import sys

import pytest

import pikepdf

import process_library as pl
from conftest import write_text_pdf

# A stand-in for pdfcompress that, like the real one, globs its input argument.
FAKE = f"""#!{sys.executable}
import glob, shutil, sys
src, out = sys.argv[1], sys.argv[sys.argv.index("-o") + 1]
found = glob.glob(src)
if not found:
    print("ERROR: No PDF files found matching pattern: " + src)
    sys.exit(1)
shutil.copyfile(found[0], out)
"""


@pytest.fixture
def fake_compressor(tmp_path):
    exe = tmp_path / "pdfcompress"
    exe.write_text(FAKE)
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    return str(exe)


@pytest.mark.parametrize("name", ["Pronea 600i [6i].pdf", "what?.pdf", "star*.pdf",
                                  "plain.pdf"])
def test_glob_characters_in_the_source_name(tmp_path, fake_compressor, name):
    src = tmp_path / "raw" / name
    src.parent.mkdir()
    write_text_pdf(str(src), ["page 1"])
    dst = tmp_path / "out" / "nikon-pronea-600i-repair-manual.pdf"
    assert pl.compress_to(fake_compressor, str(src), str(dst)) == dst.stat().st_size
    with pikepdf.open(dst) as pdf:
        assert len(pdf.pages) == 1
    assert os.listdir(dst.parent) == [dst.name]          # nothing else left beside it


def test_failure_leaves_nothing_behind(tmp_path):
    exe = tmp_path / "fail"
    exe.write_text(f"#!{sys.executable}\nimport sys; print('boom'); sys.exit(1)\n")
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    src = tmp_path / "a.pdf"
    write_text_pdf(str(src), ["page 1"])
    dst = tmp_path / "out" / "a.pdf"
    with pytest.raises(RuntimeError, match="boom"):
        pl.compress_to(str(exe), str(src), str(dst))
    assert not dst.exists()


def test_compressor_gets_a_decrypted_source_without_an_empty_form(tmp_path, fake_compressor):
    """The two things that break pdfCompress's page join (see pipeline/pdf_repair.py)."""
    plain = tmp_path / "plain.pdf"
    write_text_pdf(str(plain), ["page 1", "page 2"])
    with pikepdf.open(plain) as pdf:
        pdf.Root.AcroForm = pikepdf.Dictionary(Fields=pikepdf.Array())
        pdf.save(tmp_path / "locked.pdf", encryption=pikepdf.Encryption(owner="secret", user=""))
    dst = tmp_path / "out" / "a.pdf"
    pl.compress_to(fake_compressor, str(tmp_path / "locked.pdf"), str(dst))
    with pikepdf.open(dst) as pdf:
        assert not pdf.is_encrypted and "/AcroForm" not in pdf.Root
        assert len(pdf.pages) == 2


def test_a_source_needing_a_password_fails_cleanly(tmp_path, fake_compressor):
    plain = tmp_path / "plain.pdf"
    write_text_pdf(str(plain), ["page 1"])
    with pikepdf.open(plain) as pdf:
        pdf.save(tmp_path / "locked.pdf", encryption=pikepdf.Encryption(owner="o", user="u"))
    dst = tmp_path / "out" / "a.pdf"
    with pytest.raises(pikepdf.PasswordError):
        pl.compress_to(fake_compressor, str(tmp_path / "locked.pdf"), str(dst))
    assert not dst.exists()


BLOATING = f"""#!{sys.executable}
import glob, sys
src, out = sys.argv[1], sys.argv[sys.argv.index("-o") + 1]
data = open(glob.glob(src)[0], "rb").read()
open(out, "wb").write(data + b"\\n%" + b"x" * 100000)
"""


def test_a_bigger_copy_is_never_kept(tmp_path):
    """A compressor that makes the file bigger: the cleaned original is staged."""
    exe = tmp_path / "bloat"
    exe.write_text(BLOATING)
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    plain = tmp_path / "plain.pdf"
    write_text_pdf(str(plain), ["page 1"])
    with pikepdf.open(plain) as pdf:
        pdf.save(tmp_path / "locked.pdf", encryption=pikepdf.Encryption(owner="secret", user=""))
    dst = tmp_path / "out" / "a.pdf"
    size = pl.compress_to(str(exe), str(tmp_path / "locked.pdf"), str(dst))
    assert size == dst.stat().st_size < 100000
    with pikepdf.open(dst) as pdf:
        assert not pdf.is_encrypted                     # the cleaned original, not the raw
    assert os.listdir(dst.parent) == [dst.name]


def test_a_smaller_compressed_copy_wins(tmp_path):
    exe = tmp_path / "shrink"
    exe.write_text(f"""#!{sys.executable}
import pikepdf, sys
src, out = sys.argv[1], sys.argv[sys.argv.index("-o") + 1]
source = pikepdf.open(src); pdf = pikepdf.new(); pdf.pages.append(source.pages[0]); pdf.save(out)
""")
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    src = tmp_path / "big.pdf"
    write_text_pdf(str(src), [f"page {i}" for i in range(50)])
    dst = tmp_path / "out" / "a.pdf"
    pl.compress_to(str(exe), str(src), str(dst))
    with pikepdf.open(dst) as pdf:
        assert len(pdf.pages) == 1                      # the compressor's output


@pytest.mark.parametrize("percent,kept", [(79, "compressed"), (80, "original"), (95, "original")])
def test_the_compressed_copy_must_save_enough(tmp_path, monkeypatch, capsys, percent, kept):
    """Under 80% of the original's size, or the original is staged untouched."""
    from pipeline import pdf_repair
    monkeypatch.setattr(pdf_repair, "prepare_for_compression",
                        lambda src, dst: shutil.copyfile(src, dst) and [])
    exe = tmp_path / "shrink"
    exe.write_text(f"""#!{sys.executable}
import sys
open(sys.argv[sys.argv.index("-o") + 1], "wb").write(b"c" * {percent * 10})
""")
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    src = tmp_path / "a.pdf"
    src.write_bytes(b"o" * 1000)
    dst = tmp_path / "out" / "a.pdf"
    size = pl.compress_to(str(exe), str(src), str(dst))
    assert size == (1000 if kept == "original" else percent * 10) == dst.stat().st_size
    assert dst.read_bytes()[:1] == (b"o" if kept == "original" else b"c")
    assert ("keeping the original" in capsys.readouterr().out) == (kept == "original")
