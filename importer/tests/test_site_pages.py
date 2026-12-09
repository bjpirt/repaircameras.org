"""site_pages: which repaircameras.org pages `process` links a document from,
and its link stage end to end against a tmp checkout (IA faked)."""

import os

import pytest

import process_library as pl
from pipeline import site_pages as sp
from conftest import make_row, read_library

STEM = "pentax-smc-takumar-50mm-f1-4-repair-manual"


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "repo"
    (root / "site" / "files").mkdir(parents=True)
    (root / "site" / "cameras").mkdir()
    (root / "site" / "lenses").mkdir()
    return root


def page(root, rel, text):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def item_text(section, make, model, archives=()):
    listed = "".join(f"  - {a}\n" for a in archives)
    return (f"---\nlayout: item.11ty.tsx\ntags:\n  - {section}\nmanufacturer: {make}\n"
            f"model: {model}\nrelatedFiles:\nrelatedLinks:\nrelatedArchives:\n{listed}---\n")


def lens_row(state="ready", **kw):
    fields = dict(ProductType="lenses", DocType="repair-manual", Manufacturer="Pentax",
                  Model="SMC Takumar 50mm f/1.4")
    fields.update(kw)
    return make_row("l1", "l.pdf", state, **fields)


def camera_row(**kw):
    fields = dict(ProductType="film-cameras", DocType="repair-manual", Manufacturer="Pentax",
                  Model="MX")
    fields.update(kw)
    return make_row("c1", "c.pdf", "ready", **fields)


def plan(repo, row):
    actions, notes, linked = sp.plan_page_links(str(repo), row, STEM)
    return {os.path.relpath(p, repo): (kind, body) for kind, p, body in actions}, notes, linked


# -- where pages are --------------------------------------------------------------

@pytest.mark.parametrize("section,model,expected", [
    (sp.LENSES, "SMC Takumar 50mm f/1.4", "smc-takumar-50mm-f1-4"),   # the site's own
    (sp.LENSES, "AF-S 28-70mm f/2.8D IF", "af-s-28-70mm-f2-8d-if"),
    (sp.CAMERAS, "Retina IIIs", "retina-iiis"),
    (sp.CAMERAS, "AE-1", "ae-1"),
])
def test_slug(section, model, expected):
    assert sp.slug(section, model) == expected


def test_section_follows_product_type():
    assert sp.section_for(lens_row()) is sp.LENSES
    assert sp.section_for(camera_row()) is sp.CAMERAS
    assert sp.section_for(camera_row(ProductType="shutters")) is sp.SHUTTERS
    assert sp.section_for(camera_row(ProductType="flashes")) is sp.CAMERAS


def test_new_shutter_gets_a_shutter_page_and_shutter_index(repo):
    row = camera_row(ProductType="shutters", Manufacturer="Compur", Model="Compur-Rapid")
    actions, _notes, linked = plan(repo, row)
    assert linked
    assert list(actions) == ["site/shutters/compur/index.md",
                             "site/shutters/compur/compur-rapid.md"]
    index = actions["site/shutters/compur/index.md"][1]
    assert "manufacturer: Compur\nitemCollection: shutters\nitemLabel: Shutter\n" in index
    body = actions["site/shutters/compur/compur-rapid.md"][1]
    assert body == item_text("shutters", "Compur", "Compur-Rapid", [STEM])


# -- lenses -----------------------------------------------------------------------

def test_new_lens_gets_a_lens_page_and_lens_index(repo):
    actions, _notes, linked = plan(repo, lens_row())
    assert linked
    assert list(actions) == ["site/lenses/pentax/index.md",
                             "site/lenses/pentax/smc-takumar-50mm-f1-4.md"]
    index = actions["site/lenses/pentax/index.md"][1]
    assert "manufacturer: Pentax\nitemCollection: lenses\nitemLabel: Lens\n" in index
    body = actions["site/lenses/pentax/smc-takumar-50mm-f1-4.md"][1]
    assert body == item_text("lenses", "Pentax", "SMC Takumar 50mm f/1.4", [STEM])


def test_existing_lens_index_is_left_alone(repo):
    page(repo, "site/lenses/pentax/index.md", "existing")
    actions, _, _ = plan(repo, lens_row())
    assert list(actions) == ["site/lenses/pentax/smc-takumar-50mm-f1-4.md"]


def test_existing_lens_page_is_appended_to(repo):
    page(repo, "site/lenses/pentax/smc-takumar-50mm-f1-4.md",
         item_text("lenses", "Pentax", "SMC Takumar 50mm f/1.4") + "\nTest lens.\n")
    actions, notes, _ = plan(repo, lens_row())
    kind, body = actions["site/lenses/pentax/smc-takumar-50mm-f1-4.md"]
    assert kind == "append" and f"relatedArchives:\n  - {STEM}\n---" in body
    assert body.endswith("\nTest lens.\n")


def test_lens_already_paged_under_cameras_is_linked_there(repo):
    page(repo, "site/cameras/canon/e-f.md", item_text("cameras", "Canon", "E-F"))
    actions, _, _ = plan(repo, lens_row(Manufacturer="Canon", Model="E-F"))
    assert list(actions) == ["site/cameras/canon/e-f.md"]          # no second page


def test_covered_items_link_whichever_section_has_the_page(repo):
    page(repo, "site/cameras/mamiya/m645.md", item_text("cameras", "Mamiya", "M645"))
    row = lens_row(Manufacturer="Mamiya", Model="Sekor C 80mm f/2.8",
                   CamerasCovered="(Mamiya, M645), (Mamiya, RB67)")
    actions, notes, _ = plan(repo, row)
    assert actions["site/cameras/mamiya/m645.md"][0] == "append"
    assert "site/lenses/mamiya/sekor-c-80mm-f2-8.md" in actions          # headline created
    assert not any("rb67" in p for p in actions)                       # covered: never created
    assert any("RB67" in n and "add it by hand" in n for n in notes)


# -- cameras are as before --------------------------------------------------------

def test_new_camera_gets_a_camera_page_and_plain_index(repo):
    actions, _, _ = plan(repo, camera_row(Manufacturer="Norita", Model="66"))
    assert list(actions) == ["site/cameras/norita/index.md", "site/cameras/norita/66.md"]
    assert "itemCollection" not in actions["site/cameras/norita/index.md"][1]
    assert "tags:\n  - cameras\n" in actions["site/cameras/norita/66.md"][1]


def test_various_names_no_page(repo):
    actions, notes, linked = plan(repo, camera_row(Model="Various"))
    assert actions == {} and not linked


def test_already_linked_from_a_lens_page_elsewhere(repo):
    page(repo, "site/lenses/pentax/other.md",
         item_text("lenses", "Pentax", "Other", [STEM]))
    actions, notes, linked = plan(repo, lens_row(Model="Various"))
    assert linked and any("lenses/pentax/other.md" in n for n in notes)


def test_add_related_archive_is_idempotent():
    text = item_text("lenses", "Pentax", "X")
    once, changed = sp.add_related_archive(text, STEM)
    assert changed
    assert sp.add_related_archive(once, STEM) == (once, False)


# -- the link stage end to end ----------------------------------------------------

class FakeItem:
    def __init__(self, identifier):
        self.files = [{"name": f"{STEM}.pdf", "source": "original", "size": "1234"}]


class FakeResponse:
    content = b"\xff\xd8 jpeg"

    def raise_for_status(self):
        pass


class FakeSession:
    def get(self, url, timeout=None):
        return FakeResponse()


@pytest.fixture
def fake_ia(monkeypatch):
    import internetarchive
    monkeypatch.setattr(internetarchive, "get_item", FakeItem)
    monkeypatch.setattr(internetarchive, "get_session", lambda: FakeSession())
    monkeypatch.setattr(pl, "ia_credentials_ok", lambda: (True, ""))


def run_update_repo(repo, *extra):
    try:
        pl.main(["process", "--repo", str(repo), "--no-scan", *extra])
    except SystemExit as e:
        assert e.code in (0, None)
    pl._STORE = None


@pytest.fixture
def archived_lens(isolate_paths):
    store = pl.LibraryStore(pl.LIBRARY_PATH, pl.COLUMNS)
    store.load()
    store.save([lens_row("archived", ArchiveId=f"repaircameras-{STEM}",
                         ArchiveThumbnail="2026-11-18",
                         OutputPath=f"lenses/Pentax/{STEM}.pdf")])
    pl._STORE = None


def test_update_repo_puts_a_lens_in_the_lens_section(repo, fake_ia, archived_lens):
    run_update_repo(repo, "--dry-run")
    assert not (repo / "site" / "lenses" / "pentax").exists()      # dry run writes nothing

    run_update_repo(repo)
    lens_dir = repo / "site" / "lenses" / "pentax"
    assert (lens_dir / "smc-takumar-50mm-f1-4.md").read_text() == \
        item_text("lenses", "Pentax", "SMC Takumar 50mm f/1.4", [STEM])
    assert "itemCollection: lenses" in (lens_dir / "index.md").read_text()
    assert (repo / "site" / "_data" / "ia" / f"{STEM}.json").exists()
    assert not (repo / "site" / "cameras" / "pentax").exists()
    assert read_library()["l1"]["State"] == "processed"
