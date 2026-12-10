import { describe, it, expect, vi, beforeEach } from "vitest";
import {
  fetchLinkEntry,
  fetchMakeRecord,
  fetchProductRecord,
  fetchSeriesRecord,
  linkEntryChanges,
  makeRecordChanges,
  productRecordChanges,
  seriesRecordChanges,
} from "./github-content";
import { fetchTextFile, type FileChange } from "./github";

vi.mock("./github", async (importOriginal) => ({
  ...(await importOriginal<typeof import("./github")>()),
  fetchTextFile: vi.fn(),
}));

vi.mock("../config", () => ({
  config: { repoOwner: "test-owner", repoName: "test-repo", repoBranch: "main" },
}));

const source = { owner: "contributor", ref: "draft/2026-12-04-abcd" };

const textOf = (changes: FileChange[], path: string) => {
  const change = changes.find((c) => c.path === path);
  if (!change || !("text" in change)) throw new Error(`No text change for ${path}`);
  return change.text;
};

beforeEach(() => {
  vi.mocked(fetchTextFile).mockReset();
});

describe("product records", () => {
  it("reads a product from the given source", async () => {
    vi.mocked(fetchTextFile).mockResolvedValue({
      text: "---\nmodel: MX\nproductType: film-cameras\n---\n\nA compact SLR.\n",
      sha: "s",
    });
    const product = await fetchProductRecord("token", source, "pentax/mx");
    expect(fetchTextFile).toHaveBeenCalledWith("token", "data/products/pentax/mx.md", source);
    expect(product).toMatchObject({ model: "MX", productType: "film-cameras", body: "A compact SLR." });
  });

  it("explains a missing product", async () => {
    vi.mocked(fetchTextFile).mockResolvedValue(null);
    await expect(fetchProductRecord("token", source, "pentax/zz")).rejects.toThrow(
      "There's no product at data/products/pentax/zz.md",
    );
  });

  it("writes the record and each new link's JSON and thumbnail", () => {
    const thumbnail = new Blob(["jpg"]);
    const changes = productRecordChanges(
      "pentax/mx",
      { model: "MX", productType: "film-cameras", aliases: [], relatedLinks: ["mx-video"], troubleshooting: [], body: "B" },
      [{ id: "mx-video", title: "MX video", url: "https://example.com", description: "", thumbnailBlob: thumbnail }],
    );
    expect(changes.map((c) => c.path)).toEqual([
      "data/products/pentax/mx.md",
      "site/_data/links/mx-video.json",
      "site/_data/links/mx-video.jpg",
    ]);
    expect(textOf(changes, "data/products/pentax/mx.md")).toBe(
      "---\nmodel: MX\nproductType: film-cameras\nrelatedLinks:\n  - mx-video\n---\n\nB\n",
    );
  });
});

describe("make records", () => {
  it("reads and writes a make", async () => {
    vi.mocked(fetchTextFile).mockResolvedValue({ text: "---\nname: Nikon\n---\n\n\n", sha: "s" });
    const make = await fetchMakeRecord("token", source, "nikon");
    expect(make).toEqual({ name: "Nikon", aliases: [], body: "" });
    expect(makeRecordChanges("nikon", { ...make, aliases: ["Nikkormat"] })).toEqual([
      { path: "data/makes/nikon.md", text: "---\nname: Nikon\naliases:\n  - Nikkormat\n---\n\n\n" },
    ]);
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

describe("series", () => {
  it("reads and writes a series record, keeping the importer's fields", async () => {
    const text =
      "---\ntitle: SPT Journal\nhint: Its issues\ndocTypes:\n  - issue\nkind: periodical\n" +
      "importer:\n  folder: spt-journal\n  issueProse: SPT Journal\n---\n\nD\n";
    vi.mocked(fetchTextFile).mockResolvedValue({ text, sha: "s" });
    const series = await fetchSeriesRecord("token", source, "spt-journal");
    expect(series).toMatchObject({ title: "SPT Journal", body: "D", kind: "periodical" });
    expect(fetchTextFile).toHaveBeenCalledWith("token", "data/series/spt-journal.md", source);

    expect(seriesRecordChanges("spt-journal", { ...series, cover: "issue" })).toEqual([
      { path: "data/series/spt-journal.md", text: text.replace("---\n\nD", "cover: issue\n---\n\nD") },
    ]);
  });
});
