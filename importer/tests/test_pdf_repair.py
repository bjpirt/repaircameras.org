"""pdf_repair: forms and encryption that break pdfCompress's join or IA's check."""

import pikepdf
import pytest

from pipeline import pdf_repair
import process_library as pl
from conftest import make_row, write_text_pdf


@pytest.fixture
def plain(tmp_path):
    path = tmp_path / "plain.pdf"
    write_text_pdf(str(path), ["page 1"])
    return path


def with_form(path, out, make_form):
    with pikepdf.open(path) as pdf:
        pdf.Root.AcroForm = make_form(pdf)
        pdf.save(out)
    return out


def has_form(path):
    with pikepdf.open(path) as pdf:
        return "/AcroForm" in pdf.Root


@pytest.mark.parametrize("make_form", [
    lambda pdf: pikepdf.Dictionary(Fields=pikepdf.Array()),                    # Acrobat's empty form
    lambda pdf: pikepdf.Dictionary(DA=pikepdf.String("/Helv 0 Tf 0 g ")),       # no /Fields
    # What pdfunite leaves: /AcroForm pointing at an unrelated object (a font).
    lambda pdf: pdf.pages[0].Resources.Font.F1,
    lambda pdf: pikepdf.Dictionary(Fields=pikepdf.Array([pikepdf.Name.Nonsense])),
], ids=["empty", "no-fields", "points-at-a-font", "fields-not-dicts"])
def test_unusable_forms_are_dropped(plain, tmp_path, make_form):
    src = with_form(plain, tmp_path / "f.pdf", make_form)
    with pikepdf.open(src) as pdf:
        assert pdf_repair.drop_unusable_form(pdf)
        assert "/AcroForm" not in pdf.Root


def test_a_form_with_fields_is_kept(plain, tmp_path):
    def real_form(pdf):
        field = pdf.make_indirect(pikepdf.Dictionary(FT=pikepdf.Name.Tx, T=pikepdf.String("name")))
        return pikepdf.Dictionary(Fields=pikepdf.Array([field]))
    src = with_form(plain, tmp_path / "f.pdf", real_form)
    with pikepdf.open(src) as pdf:
        assert not pdf_repair.drop_unusable_form(pdf)
        assert "/AcroForm" in pdf.Root


def test_no_form_is_left_alone(plain):
    with pikepdf.open(plain) as pdf:
        assert not pdf_repair.drop_unusable_form(pdf)


def test_prepare_decrypts_an_owner_password_only_file(plain, tmp_path):
    locked = tmp_path / "locked.pdf"
    with pikepdf.open(plain) as pdf:
        pdf.save(locked, encryption=pikepdf.Encryption(owner="secret", user=""))
    out = tmp_path / "out.pdf"
    assert pdf_repair.prepare_for_compression(str(locked), str(out)) == ["decrypted"]
    with pikepdf.open(out) as pdf:
        assert not pdf.is_encrypted


def test_prepare_reports_nothing_for_a_clean_file(plain, tmp_path):
    assert pdf_repair.prepare_for_compression(str(plain), str(tmp_path / "out.pdf")) == []


def test_tagging_repairs_a_staged_file_with_a_broken_form(plain, tmp_path):
    staged = with_form(plain, tmp_path / "staged.pdf",
                       lambda pdf: pdf.pages[0].Resources.Font.F1)
    pl.tag_pdf(str(staged), str(staged), make_row("x", "x.pdf", "ready", Title="T"))
    assert not has_form(staged)
