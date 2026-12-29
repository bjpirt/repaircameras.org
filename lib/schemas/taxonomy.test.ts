import { describe, it, expect } from "vitest";
import { DocTypeSchema, SeriesSchema, taxonomyProblems, type Taxonomy } from "./taxonomy";

const style = (slug: string, label: string) => ({ slug, label, title: label, description: label });
const minimal = (): Taxonomy => ({
  "product-types": [{ slug: "film-cameras", label: "Film cameras" }],
  "product-type-identification": { rules: [{ productType: "film-cameras", pattern: "camera" }], fallback: "film-cameras" },
  "doc-types": [
    { slug: "article", display: "Article", category: "articles", hint: "an article" },
    { slug: "issue", display: "Issue", issue: true, hint: "an issue" },
  ],
  series: [{
    slug: "spt-journal",
    title: "SPT Journal",
    kind: "periodical",
    hint: "the SPT Journal",
    docTypes: ["issue"],
    importer: { folder: "spt-journal", issueProse: "the SPT Journal" },
  }],
  "doc-type-identification": { rules: [{ docType: "article", keywords: ["article"] }] },
  topics: [],
  styles: [{ productType: "film-cameras", styles: [style("tlr", "TLR")] }],
  film: [{ slug: "120", label: "120", productTypes: ["film-cameras"] }],
  mounts: [{ slug: "m42", label: "M42" }],
});

describe("DocTypeSchema", () => {
  it("rejects a field it doesn't know, so a typo can't be ignored", () => {
    const result = DocTypeSchema.safeParse({ slug: "guide", display: "Guide", hint: "a guide", catgory: "articles" });
    expect(result.success).toBe(false);
  });

  it("rejects a slug that isn't kebab-case", () => {
    expect(DocTypeSchema.safeParse({ slug: "Service Manual", display: "x", hint: "x" }).success).toBe(false);
  });
});

describe("SeriesSchema", () => {
  it("requires a periodical to say how the importer files it", () => {
    const series = { slug: "x", title: "X", kind: "periodical", hint: "x", docTypes: ["issue"] };
    expect(SeriesSchema.safeParse(series).success).toBe(false);
    expect(SeriesSchema.safeParse({ ...series, importer: { folder: "x", issueProse: "X" } }).success).toBe(true);
  });

  it("doesn't let a course carry a periodical's filing", () => {
    const course = { slug: "x", title: "X", kind: "course", hint: "x", docTypes: ["lesson"] };
    expect(SeriesSchema.safeParse(course).success).toBe(true);
    expect(SeriesSchema.safeParse({ ...course, importer: { folder: "x", issueProse: "X" } }).success).toBe(false);
  });
});

describe("taxonomyProblems", () => {
  it("finds nothing wrong with consistent files", () => {
    expect(taxonomyProblems(minimal())).toEqual([]);
  });

  it("reports references to doc types, series and product types that don't exist", () => {
    const taxonomy = minimal();
    taxonomy["doc-type-identification"].rules.push(
      { docType: "manual", keywords: ["manual"] },
      { docType: "article", series: "spt-journal", keywords: ["spt"] },
      { docType: "issue", series: "ccm", keywords: ["ccm"] },
    );
    taxonomy["product-type-identification"].fallback = "cameras";
    taxonomy.series[0].docTypes.push("lesson");
    taxonomy.series[0].categories = { guide: "manuals" };

    expect(taxonomyProblems(taxonomy)).toEqual([
      "product-type-identification names unknown product type cameras",
      "series spt-journal names unknown doc type lesson",
      "series spt-journal has a category for guide, which it doesn't list",
      "doc-type-identification names unknown doc type manual",
      "doc-type-identification: series spt-journal has no doc type article",
      "doc-type-identification names unknown series ccm",
    ]);
  });

  it("lets a rule match on paths and name an author, but not match on nothing", () => {
    const taxonomy = minimal();
    taxonomy["doc-type-identification"].rules.push(
      { docType: "article", author: "Rick Oleson", paths: ["oleson-tech-notes/"] },
      { docType: "article", author: "Someone" },
    );
    expect(taxonomyProblems(taxonomy)).toEqual([
      "doc-type-identification: a article rule has neither keywords nor paths",
    ]);
  });

  it("reports slugs used twice", () => {
    const taxonomy = minimal();
    // A doc type whose slug is the key the importer gives a series document
    taxonomy["doc-types"].push({ slug: "spt-journal-issue", display: "SPT Issue", hint: "x" });

    expect(taxonomyProblems(taxonomy)).toEqual([
      "document key spt-journal-issue is listed twice",
    ]);
  });

  it("keeps the address of the page for products with no style", () => {
    const taxonomy = minimal();
    taxonomy.styles[0].styles.push(style("other", "Other"));
    expect(taxonomyProblems(taxonomy)).toEqual(["a style can't be called other, the page for products without one"]);
  });

  it("reports styles, film and mounts used twice or for a product type that doesn't exist", () => {
    const taxonomy = minimal();
    taxonomy.styles[0].styles.push(style("tlr", "Twin lens"));
    taxonomy.styles.push({ productType: "cameras", styles: [style("slr", "SLR")] });
    taxonomy.film.push({ slug: "120", label: "120 roll", productTypes: ["cine"] });
    taxonomy.mounts.push({ slug: "m42", label: "Pentax screw" });
    expect(taxonomyProblems(taxonomy)).toEqual([
      "film 120 is listed twice",
      "mount m42 is listed twice",
      "film-cameras style tlr is listed twice",
      "styles names unknown product type cameras",
      "film 120 names unknown product type cine",
    ]);
  });

  it("reports a doc type a series lists twice", () => {
    const taxonomy = minimal();
    taxonomy.series[0].docTypes = ["issue", "article", "issue"];

    expect(taxonomyProblems(taxonomy)).toContain("spt-journal doc type issue is listed twice");
  });
});
