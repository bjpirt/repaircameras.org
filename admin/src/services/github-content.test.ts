import { describe, it, expect, vi, beforeEach } from "vitest";
import { parseFrontmatter } from "@shared/frontmatter";
import { ItemPageSchema } from "@shared/types/itemPage";
import {
  fetchItemPage,
  fetchManufacturerPage,
  itemPageChanges,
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
