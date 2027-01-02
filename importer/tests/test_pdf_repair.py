"""pdf_repair: forms, layers and encryption that break pdfCompress's join or IA's check."""

import shutil
import subprocess

import pikepdf
import pytest
from conftest import make_row, write_text_pdf

import process_library as pl
from pipeline import pdf_repair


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


def with_layers(path, out, d=None, layers=True):
    """What Word's Acrobat PDFMaker writes: a header/footer layer and no /D."""
    with pikepdf.open(path) as pdf:
        ocgs = pikepdf.Array()
        if layers:
            ocgs.append(pdf.make_indirect(pikepdf.Dictionary(
                Type=pikepdf.Name.OCG, Name=pikepdf.String("HeaderFooter"))))
        props = pikepdf.Dictionary(OCGs=ocgs)
        if d is not None:
            props.D = d
        pdf.Root.OCProperties = props
        pdf.save(out)
    return out


def test_layers_without_a_default_config_get_one_showing_every_layer(plain, tmp_path):
    src = with_layers(plain, tmp_path / "l.pdf")
    with pikepdf.open(src) as pdf:
        assert pdf_repair.repair_layers(pdf)
        props = pdf.Root.OCProperties
        assert list(props.D.ON) == list(props.OCGs)
        assert list(props.D.Order) == list(props.OCGs)


def test_layers_with_a_default_config_are_left_alone(plain, tmp_path):
    src = with_layers(plain, tmp_path / "l.pdf", d=pikepdf.Dictionary(BaseState=pikepdf.Name.ON))
    with pikepdf.open(src) as pdf:
        assert not pdf_repair.repair_layers(pdf)
        assert pdf.Root.OCProperties.D.BaseState == pikepdf.Name.ON


def test_layer_properties_with_no_layers_are_dropped(plain, tmp_path):
    src = with_layers(plain, tmp_path / "l.pdf", layers=False)
    with pikepdf.open(src) as pdf:
        assert pdf_repair.repair_layers(pdf)
        assert "/OCProperties" not in pdf.Root


def test_no_layers_are_left_alone(plain):
    with pikepdf.open(plain) as pdf:
        assert not pdf_repair.repair_layers(pdf)


def test_prepare_repairs_layers(plain, tmp_path):
    src = with_layers(plain, tmp_path / "l.pdf")
    assert pdf_repair.prepare_for_compression(str(src), str(tmp_path / "out.pdf")) == ["repaired layers"]


@pytest.mark.skipif(not shutil.which("pdftotext"), reason="needs poppler's pdftotext")
def test_tagging_repairs_staged_layers_so_poppler_reads_them_cleanly(plain, tmp_path):
    staged = with_layers(plain, tmp_path / "staged.pdf")
    def poppler_errors():
        return subprocess.run(["pdftotext", str(staged), "/dev/null"],
                              capture_output=True, text=True, check=False).stderr
    assert "default config" in poppler_errors()
    pl.tag_pdf(str(staged), str(staged), make_row("x", "x.pdf", "ready", Title="T"))
    assert poppler_errors() == ""


def test_links_to_missing_pages_are_dropped(tmp_path):
    path, out = tmp_path / "links.pdf", tmp_path / "out.pdf"
    write_text_pdf(str(path), ["page 1", "page 2"])
    with pikepdf.open(path, allow_overwriting_input=True) as pdf:
        def link(**kw):
            return pikepdf.Dictionary(Type=pikepdf.Name.Annot, Subtype=pikepdf.Name.Link,
                                      Rect=pikepdf.Array([0, 0, 10, 10]), **kw)

        def go_to(page):
            return pikepdf.Array([page, pikepdf.Name.Fit])
        pdf.pages[0].obj.Annots = pikepdf.Array([
            link(Dest=go_to(None)),
            link(A=pikepdf.Dictionary(S=pikepdf.Name.GoTo, D=go_to(None))),
            link(Dest=go_to(pdf.pages[1].obj)),
            link(A=pikepdf.Dictionary(S=pikepdf.Name.URI, URI=pikepdf.String("https://example.com"))),
        ])
        pdf.save(path)
    assert pdf_repair.prepare_for_compression(str(path), str(out)) == ["dropped 2 broken link(s)"]
    with pikepdf.open(out) as pdf:
        assert len(pdf.pages[0].obj.Annots) == 2
        assert pdf_repair.drop_broken_links(pdf) == 0


GOOD_PROFILE = bytes(36) + b"acsp" + bytes(88)


def with_profile(path, out, data=bytes(128), n=3, **extra):
    """A page whose colours go through one profile: named directly, by reference,
    inside an indexed palette, as an image's and as the default RGB."""
    with pikepdf.open(path) as pdf:
        profile = pdf.make_stream(data, N=n, **extra)

        def space():
            return pikepdf.Array([pikepdf.Name.ICCBased, profile])
        resources = pdf.pages[0].Resources
        resources.ColorSpace = pikepdf.Dictionary(
            Cs1=space(), Cs2=pdf.make_indirect(space()), DefaultRGB=space(),
            Cs3=pikepdf.Array([pikepdf.Name.Indexed, space(), 0, pikepdf.String("abc")]))
        resources.XObject = pikepdf.Dictionary(Im1=pdf.make_stream(
            bytes(n), Type=pikepdf.Name.XObject, Subtype=pikepdf.Name.Image, Width=1, Height=1,
            BitsPerComponent=8, ColorSpace=space()))
        pdf.pages[0].Contents = pdf.make_stream(
            b"/Cs1 cs " + b"0 " * n + b"sc 0 0 9 9 re f /Cs2 cs " + b"0 " * n + b"sc 9 9 9 9 re f")
        pdf.save(out)
    return out


@pytest.mark.parametrize("n, plain_name", [(1, "/DeviceGray"), (3, "/DeviceRGB"), (4, "/DeviceCMYK")])
def test_corrupted_profiles_become_plain_colours(plain, tmp_path, n, plain_name):
    src, out = with_profile(plain, tmp_path / "p.pdf", n=n), tmp_path / "out.pdf"
    assert pdf_repair.prepare_for_compression(str(src), str(out)) == ["dropped 1 corrupted colour profile(s)"]
    with pikepdf.open(out) as pdf:
        resources = pdf.pages[0].Resources
        assert resources.ColorSpace.Cs1 == plain_name
        assert resources.ColorSpace.Cs2 == plain_name
        assert resources.ColorSpace.Cs3[1] == plain_name
        assert "/DefaultRGB" not in resources.ColorSpace
        assert resources.XObject.Im1.ColorSpace == plain_name
        assert pdf_repair.drop_broken_profiles(pdf) == 0


def test_a_corrupted_profiles_named_alternative_is_used(plain, tmp_path):
    src = with_profile(plain, tmp_path / "p.pdf", Alternate=pikepdf.Name.DeviceRGB)
    with pikepdf.open(src) as pdf:
        assert pdf_repair.drop_broken_profiles(pdf) == 1
        assert pdf.pages[0].Resources.ColorSpace.Cs1 == "/DeviceRGB"


@pytest.mark.parametrize("options", [
    {"data": GOOD_PROFILE},
    {"n": 2},                                                       # no plain colours have two parts
    {"Alternate": pikepdf.Array([pikepdf.Name.Lab, pikepdf.Dictionary()])},
], ids=["sound", "two-parts", "alternative-not-plain"])
def test_other_profiles_are_left_alone(plain, tmp_path, options):
    src = with_profile(plain, tmp_path / "p.pdf", **options)
    with pikepdf.open(src) as pdf:
        assert pdf_repair.drop_broken_profiles(pdf) == 0
        assert pdf.pages[0].Resources.ColorSpace.Cs1[0] == "/ICCBased"


@pytest.mark.skipif(not shutil.which("pdftotext"), reason="needs poppler's pdftotext")
def test_tagging_drops_corrupted_profiles_so_poppler_reads_them_cleanly(plain, tmp_path):
    staged = with_profile(plain, tmp_path / "staged.pdf")
    def poppler_errors():
        return subprocess.run(["pdftotext", str(staged), "/dev/null"],
                              capture_output=True, text=True, check=False).stderr
    assert "ICC" in poppler_errors()
    pl.tag_pdf(str(staged), str(staged), make_row("x", "x.pdf", "ready", Title="T"))
    assert poppler_errors() == ""
