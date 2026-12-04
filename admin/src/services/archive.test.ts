import { describe, it, expect, vi, afterEach } from "vitest";
import {
  entryFromMetadata,
  lookUpArchiveItem,
  parseArchiveIdentifier,
  siteIdForIdentifier,
  toPlainText,
} from "./archive";

afterEach(() => vi.unstubAllGlobals());

describe("parseArchiveIdentifier", () => {
  it.each([
    ["https://archive.org/details/repaircameras-nikon-fe-manual", "repaircameras-nikon-fe-manual"],
    ["https://archive.org/details/nikon-fe-manual/page/n5/mode/2up", "nikon-fe-manual"],
    ["https://archive.org/download/nikon-fe-manual/nikon-fe-manual.pdf", "nikon-fe-manual"],
    ["https://archive.org/embed/nikon-fe-manual", "nikon-fe-manual"],
    ["https://www.archive.org/details/nikon_fe.manual", "nikon_fe.manual"],
    ["  nikon-fe-manual  ", "nikon-fe-manual"],
  ])("reads %j as %j", (input, identifier) => {
    expect(parseArchiveIdentifier(input)).toBe(identifier);
  });

  it.each(["", "https://example.com/details/x", "https://archive.org/search?query=nikon", "not an id!"])(
    "rejects %j",
    (input) => {
      expect(parseArchiveIdentifier(input)).toBeNull();
    },
  );
});

describe("siteIdForIdentifier", () => {
  it("drops this site's upload prefix and lowercases", () => {
    expect(siteIdForIdentifier("repaircameras-pentax-mx-service-manual")).toBe("pentax-mx-service-manual");
    expect(siteIdForIdentifier("Nikon_FE")).toBe("nikon_fe");
  });
});

describe("toPlainText", () => {
  it("strips HTML and tidies whitespace", () => {
    expect(toPlainText("<p>Service manual</p>\n<p>for the <b>FE</b> &amp; FE2</p>")).toBe(
      "Service manual for the FE & FE2",
    );
  });
});

describe("entryFromMetadata", () => {
  const metadata = {
    metadata: { title: "Nikon FE Service Manual", description: "<p>Full manual</p>" },
    files: [
      { name: "manual_text.pdf", source: "derivative", size: "1" },
      { name: "nikon-fe-manual.pdf", source: "original", size: "123456" },
      { name: "__ia_thumb.jpg", source: "original" },
    ],
  };

  it("takes the title, description and original PDF", () => {
    expect(entryFromMetadata("nikon-fe-manual", metadata)).toEqual({
      identifier: "nikon-fe-manual",
      file: "nikon-fe-manual.pdf",
      title: "Nikon FE Service Manual",
      description: "Full manual",
      size: 123456,
    });
  });

  it("falls back to any PDF, and to the identifier for a missing title", () => {
    const entry = entryFromMetadata("x", { metadata: {}, files: [{ name: "x.PDF" }] });
    expect(entry).toMatchObject({ file: "x.PDF", title: "x" });
    expect(entry.description).toBeUndefined();
    expect(entry.size).toBeUndefined();
  });

  it("explains when there's no such item, or it has no PDF", () => {
    expect(() => entryFromMetadata("missing", {})).toThrow('There\'s no Internet Archive item called "missing"');
    expect(() => entryFromMetadata("photos", { metadata: {}, files: [{ name: "a.jpg" }] })).toThrow(
      'The Internet Archive item "photos" has no PDF',
    );
  });
});

describe("lookUpArchiveItem", () => {
  it("fetches the item's metadata from archive.org", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        json: () => Promise.resolve({ metadata: { title: "T" }, files: [{ name: "t.pdf", source: "original" }] }),
      }),
    );

    await expect(lookUpArchiveItem("t")).resolves.toMatchObject({ identifier: "t", file: "t.pdf" });
    expect(fetch).toHaveBeenCalledWith("https://archive.org/metadata/t");
  });

  it("explains when archive.org can't be reached", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false, status: 503 }));
    await expect(lookUpArchiveItem("t")).rejects.toThrow("Couldn't reach the Internet Archive (503)");
  });
});
