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

describe("a product's specs", () => {
  const lens = { model: "50mm f/1.4", productType: "lenses" };
  const accepts = (specs: object) => ProductRecordSchema.safeParse({ ...lens, ...specs }).success;

  it("reads numeric film as text", () => {
    expect(ProductRecordSchema.parse({ model: "635", productType: "film-cameras", film: [120, "35mm"] }).film).toEqual([
      "120",
      "35mm",
    ]);
  });

  it("needs both ends of a focal length, the shorter first", () => {
    expect(accepts({ focalLength: { min: 50, max: 50 } })).toBe(true);
    expect(accepts({ focalLength: { min: 70, max: 210 } })).toBe(true);
    expect(accepts({ focalLength: { min: 210, max: 70 } })).toBe(false);
    expect(accepts({ focalLength: { min: 50 } })).toBe(false);
  });

  it("takes one aperture", () => {
    expect(accepts({ maxAperture: 1.4 })).toBe(true);
    expect(accepts({ maxAperture: 0 })).toBe(false);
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
