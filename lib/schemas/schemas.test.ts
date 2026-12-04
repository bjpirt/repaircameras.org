import { describe, it, expect } from "vitest";
import { isPendingUpload, parseIaEntry } from "./iaEntry";
import { LinkEntrySchema } from "./link";
import { PublicationEntrySchema } from "./publication";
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
