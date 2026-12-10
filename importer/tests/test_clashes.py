"""clashes: the IA identifier a row has or would get (memoised by its values)."""

import clashes


def test_identifier_follows_the_rows_values():
    row = {"OutputPath": "film-cameras/nikon/nikon-f3-manual.pdf"}
    assert clashes.identifier(row) == "repaircameras-nikon-f3-manual"
    row["OutputPath"] = "film-cameras/nikon/Nikon F3 Manual (Russian).pdf"
    assert clashes.identifier(row) == "repaircameras-nikon-f3-manual-russian"
    row["PublishedPath"] = "film-cameras/nikon/nikon-f3-repair.pdf"
    assert clashes.identifier(row) == "repaircameras-nikon-f3-repair"
    row["ArchiveId"] = " repaircameras-nikon-f3 "
    assert clashes.identifier(row) == "repaircameras-nikon-f3"
    assert clashes.identifier({}) == ""
