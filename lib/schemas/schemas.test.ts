import { describe, it, expect } from "vitest";
import { isPendingUpload, parseIaEntry, serializeIaEntry } from "./iaEntry";
import { LinkEntrySchema, serializeLinkEntry } from "./link";
import { PublicationEntrySchema, serializePublicationEntry } from "./publication";
import { parseEntry } from "./parseEntry";

const iaEntry = {
  identifier: "repaircameras-pentax-mx-service-manual",
  file: "pentax-mx-service-manual.pdf",
  title: "Pentax MX Service Manual",
  description: "Service manual for the Pentax MX",
  size: 1234,
};

describe("parseEntry", () => {
  it("returns the parsed data when valid", () => {
    expect(parseEntry(LinkEntrySchema, "x.json", {
      title: "A video",
      url: "https://example.com/video",
    })).toEqual({ title: "A video", url: "https://example.com/video", description: "" });
  });

  it("names the file and each problem when invalid", () => {
    expect(() =>
      parseEntry(LinkEntrySchema, "site/_data/links/bad.json", { title: "", url: "nope" }),
    ).toThrow(
      "site/_data/links/bad.json is invalid: title: Title is required; url: URL must be a full web address",
    );
  });
});

describe("parseIaEntry", () => {
  it("accepts a complete entry", () => {
    expect(parseIaEntry("pentax-mx-service-manual", iaEntry)).toEqual(iaEntry);
  });

  it("accepts publication issue fields", () => {
    const issue = { ...iaEntry, publication: "spt-journal", date: "1972-05", issue: "May-June" };
    expect(parseIaEntry("issue", issue)).toEqual(issue);
  });

  it("accepts a year-only issue date", () => {
    expect(parseIaEntry("issue", { ...iaEntry, date: "1973" }).date).toBe("1973");
  });

  it("rejects a malformed issue date", () => {
    expect(() => parseIaEntry("issue", { ...iaEntry, date: "May 1972" })).toThrow(
      "site/_data/ia/issue.json is invalid: date: Date must be YYYY or YYYY-MM",
    );
  });

  it("rejects an entry without a title", () => {
    expect(() => parseIaEntry("untitled", { ...iaEntry, title: "" })).toThrow(
      "title: Title is required",
    );
  });

  it("rejects an entry still waiting for its upload", () => {
    expect(() =>
      parseIaEntry("shared-manual", { ...iaEntry, identifier: "", file: "" }),
    ).toThrow(
      'site/_data/ia/shared-manual.json is waiting for its Internet Archive upload',
    );
  });
});

describe("isPendingUpload", () => {
  it("is true while the identifier or file is blank", () => {
    expect(isPendingUpload({ identifier: "", file: "" })).toBe(true);
    expect(isPendingUpload({ identifier: "item", file: " " })).toBe(true);
    expect(isPendingUpload({ identifier: " ", file: "x.pdf" })).toBe(true);
  });

  it("is false once both are filled in", () => {
    expect(isPendingUpload({ identifier: "item", file: "x.pdf" })).toBe(false);
  });
});

describe("PublicationEntrySchema", () => {
  it("defaults the description and keeps an optional cover", () => {
    expect(PublicationEntrySchema.parse({ title: "SPT Journal", cover: "issue-1" })).toEqual({
      title: "SPT Journal",
      description: "",
      cover: "issue-1",
    });
  });
});

describe("serializeIaEntry", () => {
  it("writes the fields in the existing files' order, leaving out unset ones", () => {
    const json = serializeIaEntry({ title: "Issue", size: 10, file: "x.pdf", identifier: "item", date: "1972-05" });
    expect(Object.keys(JSON.parse(json))).toEqual(["identifier", "file", "title", "size", "date"]);
    expect(json.endsWith("}\n")).toBe(true);
  });

  it("round-trips through parseIaEntry", () => {
    expect(parseIaEntry("x", JSON.parse(serializeIaEntry(iaEntry)))).toEqual(iaEntry);
  });
});

describe("serializeLinkEntry", () => {
  it("writes the title, URL and description", () => {
    expect(JSON.parse(serializeLinkEntry({ title: "T", url: "https://x.com", description: "D" }))).toEqual({
      title: "T",
      url: "https://x.com",
      description: "D",
    });
  });
});

describe("serializePublicationEntry", () => {
  it("writes the title, description and cover, leaving out an unset cover", () => {
    expect(JSON.parse(serializePublicationEntry({ title: "SPT Journal", description: "D", cover: "issue-1" }))).toEqual({
      title: "SPT Journal",
      description: "D",
      cover: "issue-1",
    });
    expect(Object.keys(JSON.parse(serializePublicationEntry({ title: "T", description: "" })))).toEqual([
      "title",
      "description",
    ]);
  });
});
