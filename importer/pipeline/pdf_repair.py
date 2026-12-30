"""
Making PDFs safe to compress and acceptable to the Internet Archive.

pdfCompress splits a PDF into pages (pdfseparate), compresses each, and joins
them back with pdfunite. Two things in the scans break that join, and a third
gets past it but not past IA's check:

  * Encryption. Many scans carry an owner password with an EMPTY user password
    (Acrobat's "restrict editing/copying"): they open without a prompt, so they
    look unencrypted, but pdfseparate copies the encryption onto every page and
    pdfunite refuses: "Could not merge encrypted files".
  * An empty form (/AcroForm with /Fields []), left by Acrobat on documents that
    have no fields at all. A page pdfCompress keeps as the original (compressing
    it didn't help) keeps that form, and pdfunite (poppler 26.01) copies a form
    that isn't in its FIRST input without renumbering its references. The
    joined file's /AcroForm then points at an unrelated object (a font, an
    appearance stream) or a missing one. qpdf calls that fine; IA's check
    (poppler: "Can't get Fields array") rejects the upload as "Syntax error
    detected in pdf data".

  * Layers (/OCProperties) without their default configuration (/D), which the
    PDF standard requires. Word's Acrobat PDFMaker writes one for its header and
    footer layer and leaves /D out. qpdf calls it fine; poppler says "Expected
    the default config" and IA rejects the upload as "Syntax error detected in
    pdf data". repair_layers() adds a /D that shows every layer, as a viewer
    does without one, or drops /OCProperties when it has no layers to configure.

prepare_for_compression() fixes all three before pdfCompress sees the file.
drop_unusable_form() and repair_layers() also run when tagging, so a file
already staged with either is repaired on its next run instead of needing
recompressing.

A form is kept only if it has fields — a non-empty /Fields array of
dictionaries. Anything else carries nothing a reader can use.
"""

import pikepdf


def drop_unusable_form(pdf: "pikepdf.Pdf") -> bool:
    """Remove /AcroForm unless it holds real fields. True if it was removed."""
    if "/AcroForm" not in pdf.Root:
        return False
    form = pdf.Root.AcroForm
    fields = form.get("/Fields") if isinstance(form, pikepdf.Dictionary) else None
    if (isinstance(fields, pikepdf.Array) and len(fields)
            and all(isinstance(f, pikepdf.Dictionary) for f in fields)):
        return False
    del pdf.Root["/AcroForm"]
    return True


def repair_layers(pdf: "pikepdf.Pdf") -> bool:
    """Give /OCProperties the default configuration (/D) it must have, turning
    every layer on, or remove it if it lists no layers. True if it changed."""
    if "/OCProperties" not in pdf.Root:
        return False
    props = pdf.Root.OCProperties
    layers = props.get("/OCGs") if isinstance(props, pikepdf.Dictionary) else None
    if not (isinstance(layers, pikepdf.Array) and len(layers)):
        del pdf.Root["/OCProperties"]
        return True
    if isinstance(props.get("/D"), pikepdf.Dictionary):
        return False
    props.D = pikepdf.Dictionary(ON=pikepdf.Array(list(layers)),
                                 Order=pikepdf.Array(list(layers)))
    return True


def prepare_for_compression(src: str, dst: str) -> list:
    """Write src to dst unencrypted, without an unusable form and with usable
    layers. Returns what was changed, for the log (e.g. ["decrypted",
    "dropped empty form"]).

    Only an empty user password can be opened here; a file that needs a password
    to open raises, as it should — there's nothing to compress without it."""
    changes = []
    with pikepdf.open(src) as pdf:
        if pdf.is_encrypted:
            changes.append("decrypted")          # save() writes it unencrypted
        if drop_unusable_form(pdf):
            changes.append("dropped empty form")
        if repair_layers(pdf):
            changes.append("repaired layers")
        pdf.save(dst)
    return changes
