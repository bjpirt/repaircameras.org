import { describe, it, expect } from "vitest";
import { DocTypeSchema, taxonomyProblems, type Taxonomy } from "./taxonomy";

const minimal = (): Taxonomy => ({
  "product-types": [{ slug: "film-cameras", label: "Film cameras", section: "cameras" }],
  "product-type-guesses": { rules: [{ productType: "film-cameras", pattern: "camera" }], fallback: "film-cameras" },
  "doc-types": [
    { slug: "article", display: "Article", category: "articles", hint: "an article" },
    { slug: "issue", display: "Issue", issue: true, hint: "an issue" },
  ],
  series: [{
    slug: "spt-journal",
    display: "SPT Journal",
    hint: "the SPT Journal",
    docTypes: [{ docType: "issue", slug: "spt-journal", display: "SPT Journal" }],
  }],
  "doc-type-guesses": { rules: [{ docType: "article", keywords: ["article"] }] },
  makes: [{ name: "Fuji", aliases: ["Fujica"] }],
  topics: [],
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

describe("taxonomyProblems", () => {
  it("finds nothing wrong with consistent files", () => {
    expect(taxonomyProblems(minimal())).toEqual([]);
  });

  it("reports references to doc types, series and product types that don't exist", () => {
    const taxonomy = minimal();
    taxonomy["doc-type-guesses"].rules.push(
      { docType: "manual", keywords: ["manual"] },
      { docType: "article", series: "spt-journal", keywords: ["spt"] },
      { docType: "issue", series: "ccm", keywords: ["ccm"] },
    );
    taxonomy["product-type-guesses"].fallback = "cameras";
    taxonomy.series[0].docTypes.push({ docType: "lesson", slug: "spt-lesson", display: "SPT Lesson" });

    expect(taxonomyProblems(taxonomy)).toEqual([
      "product-type-guesses names unknown product type cameras",
      "series spt-journal names unknown doc type lesson",
      "doc-type-guesses names unknown doc type manual",
      "doc-type-guesses: series spt-journal has no doc type article",
      "doc-type-guesses names unknown series ccm",
    ]);
  });

  it("reports slugs and make names used twice, whatever their case", () => {
    const taxonomy = minimal();
    taxonomy.makes.push({ name: "FUJICA" });
    taxonomy.series[0].docTypes.push({ docType: "issue", slug: "article", display: "Again" });

    expect(taxonomyProblems(taxonomy)).toEqual([
      "document slug article is listed twice",
      "make or alias fujica is listed twice",
      "spt-journal doc type issue is listed twice",
    ]);
  });
});
