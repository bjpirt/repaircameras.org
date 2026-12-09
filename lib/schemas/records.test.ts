import { describe, expect, it } from "vitest";
import { MakeRecordSchema, ProductRecordSchema, SeriesRecordSchema } from "./records";

describe("MakeRecordSchema", () => {
  it("defaults aliases", () => {
    expect(MakeRecordSchema.parse({ name: "Nikon" })).toEqual({ name: "Nikon", aliases: [] });
  });

  it("rejects a blank name and unknown fields", () => {
    expect(MakeRecordSchema.safeParse({ name: "" }).success).toBe(false);
    expect(MakeRecordSchema.safeParse({ name: "Nikon", manufacturer: "Nikon" }).success).toBe(false);
  });
});

describe("ProductRecordSchema", () => {
  it("reads a numeric model as a string and fills defaults", () => {
    expect(ProductRecordSchema.parse({ model: 139, productType: "film-cameras" })).toEqual({
      model: "139",
      productType: "film-cameras",
      aliases: [],
      relatedLinks: [],
      troubleshooting: [],
    });
  });

  it("needs a kebab-case product type and refuses a manufacturer field", () => {
    expect(ProductRecordSchema.safeParse({ model: "F2", productType: "Film Cameras" }).success).toBe(false);
    expect(
      ProductRecordSchema.safeParse({ model: "F2", productType: "film-cameras", manufacturer: "Nikon" }).success,
    ).toBe(false);
  });
});

describe("SeriesRecordSchema", () => {
  const periodical = {
    title: "SPT Journal",
    kind: "periodical",
    hint: "h",
    docTypes: ["issue", "article"],
    importer: { folder: "spt-journal", issueProse: "p", articleProse: "a", articleTitleSuffix: "s" },
  };

  it("takes a series without its slug, with an optional cover", () => {
    expect(SeriesRecordSchema.parse({ ...periodical, cover: "spt-1972-05" })).toMatchObject({ cover: "spt-1972-05" });
    expect(SeriesRecordSchema.safeParse({ ...periodical, slug: "spt-journal" }).success).toBe(false);
  });

  it("refuses an importer block on a course", () => {
    const { importer, ...course } = { ...periodical, kind: "course" };
    expect(SeriesRecordSchema.safeParse(course).success).toBe(true);
    expect(SeriesRecordSchema.safeParse({ ...course, importer }).success).toBe(false);
  });
});
