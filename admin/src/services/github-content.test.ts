import { describe, it, expect, vi, beforeEach } from "vitest";
import { parseFrontmatter } from "@shared/frontmatter";
import { ItemPageSchema } from "@shared/types/itemPage";
import {
  fetchIaEntry,
  fetchItemPage,
  fetchLinkEntry,
  fetchManufacturerPage,
  fetchPublicationEntry,
  fileUsageChanges,
  iaEntryChanges,
  itemPageChanges,
  linkEntryChanges,
  publicationEntryChanges,
  manufacturerSaveChanges,
  renamedItemChanges,
} from "./github-content";
import { fetchTextFile, listDirectory, type FileChange } from "./github";

vi.mock("./github", async (importOriginal) => ({
  ...(await importOriginal<typeof import("./github")>()),
  fetchTextFile: vi.fn(),
  listDirectory: vi.fn(),
}));

vi.mock("../config", () => ({
  config: { repoOwner: "test-owner", repoName: "test-repo", repoBranch: "main" },
}));

const source = { owner: "contributor", ref: "draft/2026-12-04-abcd" };

const page = ItemPageSchema.parse({
  manufacturer: "Pentax",
  model: "MX",
  body: "A compact SLR.",
  relatedFiles: [],
  relatedLinks: ["pentax-mx-video"],
  troubleshooting: [],
});

const camera = (manufacturer: string, model: string) =>
  `---\nlayout: item.11ty.tsx\ntags:\n  - cameras\nmanufacturer: ${manufacturer}\nmodel: ${model}\n---\n`;

const textOf = (changes: FileChange[], path: string) => {
  const change = changes.find((c) => c.path === path);
  if (!change || !("text" in change)) throw new Error(`No text change for ${path}`);
  return change.text;
};

beforeEach(() => {
  vi.mocked(fetchTextFile).mockReset();
  vi.mocked(listDirectory).mockReset();
});

describe("fetchItemPage", () => {
  it("reads the page from the given source", async () => {
    vi.mocked(fetchTextFile).mockResolvedValue({ text: camera("Nikon", "FE"), sha: "sha" });

    const result = await fetchItemPage("token", source, {
      section: "cameras",
      manufacturerSlug: "nikon",
      slug: "fe",
    });

    expect(result).toMatchObject({ manufacturer: "Nikon", model: "FE" });
    expect(fetchTextFile).toHaveBeenCalledWith("token", "site/cameras/nikon/fe.md", source);
  });

  it("throws when the page doesn't exist", async () => {
    vi.mocked(fetchTextFile).mockResolvedValue(null);

    await expect(
      fetchItemPage("token", source, { section: "lenses", manufacturerSlug: "canon", slug: "nope" }),
    ).rejects.toThrow("There's no page at site/lenses/canon/nope.md");
  });
});

describe("itemPageChanges", () => {
  it("writes a lens page with the lens tags", () => {
    const changes = itemPageChanges({
      item: { section: "lenses", manufacturerSlug: "pentax", slug: "smc-50mm" },
      page,
      newLinks: [],
    });

    expect(changes.map((c) => c.path)).toEqual(["site/lenses/pentax/smc-50mm.md"]);
    expect(parseFrontmatter(textOf(changes, "site/lenses/pentax/smc-50mm.md")).attributes.tags).toEqual([
      "lenses",
    ]);
  });

  it("adds the index page for a new manufacturer", () => {
    const changes = itemPageChanges({
      item: { section: "lenses", manufacturerSlug: "tamron", slug: "sp-90mm" },
      page: { ...page, manufacturer: "Tamron" },
      newLinks: [],
      newManufacturer: { name: "Tamron", body: "", otherFrontmatter: {} },
    });

    expect(parseFrontmatter(textOf(changes, "site/lenses/tamron/index.md")).attributes).toMatchObject({
      manufacturer: "Tamron",
      itemCollection: "lenses",
    });
  });

  it("writes each new link's JSON and thumbnail", () => {
    const thumbnail = new Blob(["jpg"], { type: "image/jpeg" });
    const changes = itemPageChanges({
      item: { section: "cameras", manufacturerSlug: "pentax", slug: "mx" },
      page,
      newLinks: [
        {
          id: "pentax-mx-video",
          title: "Pentax MX teardown",
          url: "https://example.com/mx",
          description: "A full teardown",
          thumbnailBlob: thumbnail,
        },
      ],
    });

    expect(JSON.parse(textOf(changes, "site/_data/links/pentax-mx-video.json"))).toEqual({
      title: "Pentax MX teardown",
      url: "https://example.com/mx",
      description: "A full teardown",
    });
    expect(changes).toContainEqual({ path: "site/_data/links/pentax-mx-video.jpg", binary: thumbnail });
  });
});

describe("fetchManufacturerPage", () => {
  it("reads a manufacturer's index page", async () => {
    vi.mocked(fetchTextFile).mockResolvedValue({
      text: "---\ntags: manufacturers\nmanufacturer: Canon\n---\n",
      sha: "sha",
    });

    await expect(fetchManufacturerPage("token", source, "lenses", "canon")).resolves.toMatchObject({
      name: "Canon",
    });
    expect(fetchTextFile).toHaveBeenCalledWith("token", "site/lenses/canon/index.md", source);
  });
});

describe("renamedItemChanges", () => {
  it("rewrites each item with the new manufacturer name", () => {
    const changes = renamedItemChanges(
      [{ path: "site/cameras/asahi/sp.md", markdown: camera("Asahi", "SP") }],
      "cameras",
      "Asahi Pentax",
    );

    expect(changes.map((c) => c.path)).toEqual(["site/cameras/asahi/sp.md"]);
    expect(parseFrontmatter(textOf(changes, "site/cameras/asahi/sp.md")).attributes).toMatchObject({
      manufacturer: "Asahi Pentax",
      model: "SP",
      tags: ["cameras"],
    });
  });

  it("leaves items that already have the name alone", () => {
    expect(
      renamedItemChanges([{ path: "a.md", markdown: camera("Pentax", "MX") }], "cameras", "Pentax"),
    ).toEqual([]);
  });
});

describe("manufacturerSaveChanges", () => {
  const manufacturer = { name: "Asahi Pentax", body: "", otherFrontmatter: { tags: "manufacturers" } };

  it("only writes the index page when the name hasn't changed", async () => {
    const changes = await manufacturerSaveChanges("token", source, "cameras", "asahi", manufacturer, "Asahi Pentax");

    expect(changes.map((c) => c.path)).toEqual(["site/cameras/asahi/index.md"]);
    expect(listDirectory).not.toHaveBeenCalled();
  });

  it("only writes the index page for a new manufacturer", async () => {
    const changes = await manufacturerSaveChanges("token", source, "cameras", "asahi", manufacturer, null);
    expect(changes.map((c) => c.path)).toEqual(["site/cameras/asahi/index.md"]);
  });

  it("renames every item in the manufacturer's folder when the name changes", async () => {
    vi.mocked(listDirectory).mockResolvedValue([
      { name: "index.md", path: "site/cameras/asahi/index.md", sha: "1", type: "file" },
      { name: "sp.md", path: "site/cameras/asahi/sp.md", sha: "2", type: "file" },
      { name: "k2.md", path: "site/cameras/asahi/k2.md", sha: "3", type: "file" },
    ]);
    vi.mocked(fetchTextFile).mockImplementation(async (_token, path) => ({
      text: camera("Asahi", path.endsWith("sp.md") ? "SP" : "K2"),
      sha: "sha",
    }));

    const changes = await manufacturerSaveChanges("token", source, "cameras", "asahi", manufacturer, "Asahi");

    expect(listDirectory).toHaveBeenCalledWith("token", "site/cameras/asahi", source);
    expect(changes.map((c) => c.path)).toEqual([
      "site/cameras/asahi/index.md",
      "site/cameras/asahi/sp.md",
      "site/cameras/asahi/k2.md",
    ]);
    expect(parseFrontmatter(textOf(changes, "site/cameras/asahi/k2.md")).attributes.manufacturer).toBe(
      "Asahi Pentax",
    );
  });
});

describe("Internet Archive file entries", () => {
  it("writes an entry and its thumbnail", () => {
    const thumbnail = new Blob(["jpg"]);
    const changes = iaEntryChanges("fe-manual", { identifier: "item", file: "fe.pdf", title: "FE Manual" }, thumbnail);

    expect(JSON.parse(textOf(changes, "site/_data/ia/fe-manual.json"))).toEqual({
      identifier: "item",
      file: "fe.pdf",
      title: "FE Manual",
    });
    expect(changes).toContainEqual({ path: "site/_data/ia/fe-manual.jpg", binary: thumbnail });
  });

  it("writes no thumbnail when none is chosen", () => {
    expect(iaEntryChanges("x", { identifier: "", file: "", title: "X" }, null).map((c) => c.path)).toEqual([
      "site/_data/ia/x.json",
    ]);
  });

  it("reads an entry, including one waiting for its upload", async () => {
    vi.mocked(fetchTextFile).mockResolvedValue({ text: '{"identifier":"","file":"","title":"Shared"}', sha: "s" });
    await expect(fetchIaEntry("token", source, "shared")).resolves.toEqual({ identifier: "", file: "", title: "Shared" });
    expect(fetchTextFile).toHaveBeenCalledWith("token", "site/_data/ia/shared.json", source);
  });

  it("explains an invalid or missing entry", async () => {
    vi.mocked(fetchTextFile).mockResolvedValueOnce({ text: '{"identifier":"x","file":"x"}', sha: "s" });
    await expect(fetchIaEntry("token", source, "bad")).rejects.toThrow("site/_data/ia/bad.json is invalid");
    vi.mocked(fetchTextFile).mockResolvedValueOnce(null);
    await expect(fetchIaEntry("token", source, "gone")).rejects.toThrow("There's no file entry at site/_data/ia/gone.json");
  });
});

describe("links", () => {
  it("reads and writes a link", async () => {
    vi.mocked(fetchTextFile).mockResolvedValue({
      text: '{"title":"Video","url":"https://example.com/v","description":""}',
      sha: "s",
    });
    const link = await fetchLinkEntry("token", source, "video");
    expect(link).toEqual({ title: "Video", url: "https://example.com/v", description: "" });

    expect(linkEntryChanges("video", { ...link, title: "Better title" }, null)).toEqual([
      { path: "site/_data/links/video.json", text: expect.stringContaining('"title": "Better title"') },
    ]);
  });
});

describe("itemPageChanges with new files", () => {
  it("writes each new file's entry alongside the page", () => {
    const changes = itemPageChanges({
      item: { section: "cameras", manufacturerSlug: "pentax", slug: "mx" },
      page,
      newLinks: [],
      newFiles: [{ id: "mx-manual", entry: { identifier: "", file: "", title: "MX Manual" }, thumbnail: null }],
    });
    expect(changes.map((c) => c.path)).toEqual(["site/cameras/pentax/mx.md", "site/_data/ia/mx-manual.json"]);
  });
});

describe("fileUsageChanges", () => {
  it("adds the file to some pages and removes it from others", async () => {
    vi.mocked(fetchTextFile).mockImplementation(async (_token, path) => ({
      text: path.endsWith("fe.md")
        ? "---\nmanufacturer: Nikon\nmodel: FE\nrelatedArchives:\n  - other\n---\n"
        : "---\nmanufacturer: Nikon\nmodel: FM\nrelatedArchives:\n  - manual\n  - other\n---\n",
      sha: "s",
    }));

    const changes = await fileUsageChanges("token", source, "manual", {
      attach: [{ section: "cameras", manufacturerSlug: "nikon", slug: "fe" }],
      detach: [{ section: "cameras", manufacturerSlug: "nikon", slug: "fm" }],
    });

    expect(parseFrontmatter(textOf(changes, "site/cameras/nikon/fe.md")).attributes.relatedArchives).toEqual([
      "other",
      "manual",
    ]);
    expect(parseFrontmatter(textOf(changes, "site/cameras/nikon/fm.md")).attributes.relatedArchives).toEqual([
      "other",
    ]);
  });
});

describe("publications", () => {
  it("reads and writes a publication", async () => {
    vi.mocked(fetchTextFile).mockResolvedValue({ text: '{"title":"SPT Journal","description":"D"}', sha: "s" });
    const publication = await fetchPublicationEntry("token", source, "spt-journal");
    expect(publication).toEqual({ title: "SPT Journal", description: "D" });
    expect(fetchTextFile).toHaveBeenCalledWith("token", "site/_data/publications/spt-journal.json", source);

    expect(publicationEntryChanges("spt-journal", { ...publication, cover: "issue" })).toEqual([
      { path: "site/_data/publications/spt-journal.json", text: expect.stringContaining('"cover": "issue"') },
    ]);
  });
});
