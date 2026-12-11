import { describe, it, expect } from "vitest";
import { buildLibrary, isLibraryDocument } from "./library";
import type { Document } from "./documents";
import type { DocType } from "./schemas/taxonomy";

const docTypes: DocType[] = [
  { slug: "book", display: "Book", hint: "h" },
  { slug: "article", display: "Article", hint: "h" },
  { slug: "guide", display: "Guide", hint: "h" },
  { slug: "lesson", display: "Lesson", hint: "h" },
  { slug: "issue", display: "Issue", issue: true, hint: "h" },
];

const doc = (id: string, docType: string, title: string, products: string[] = []): Document => ({
  id, docType, products, related: [],
  entry: { identifier: `repaircameras-${id}`, file: `${id}.pdf`, title },
});

describe("isLibraryDocument", () => {
  it("is a document about no product that isn't an issue or a lesson", () => {
    expect(isLibraryDocument(doc("a", "book", "A"), docTypes)).toBe(true);
    expect(isLibraryDocument(doc("a", "guide", "A", ["nikon/f2"]), docTypes)).toBe(false);
    expect(isLibraryDocument(doc("a", "issue", "A"), docTypes)).toBe(false);
    expect(isLibraryDocument(doc("a", "lesson", "A"), docTypes)).toBe(false);
  });
});

describe("buildLibrary", () => {
  const library = buildLibrary([
    doc("shutters-1917", "book", "Inter-Lens Shutters"),
    doc("bellows", "book", "Replacement Bellows for Folding Cameras"),
    doc("bokeh", "article", "What is Bokeh"),
    doc("f2-manual", "guide", "Nikon F2 Guide", ["nikon/f2"]),
    doc("spt-1972", "issue", "SPT Journal 1972"),
    doc("table", "odd-type", "Register Distances"),
  ], docTypes);

  it("groups its documents by doc type in the vocabulary's order, by title within", () => {
    expect(library.groups.map((g) => [g.docType.slug, g.documents])).toEqual([
      ["book", ["shutters-1917", "bellows"]],
      ["article", ["bokeh"]],
      ["odd-type", ["table"]],
    ]);
    expect(library.url).toBe("/library/");
  });

  it("lists every document in it, by title", () => {
    expect(library.documents).toEqual(["shutters-1917", "table", "bellows", "bokeh"]);
  });
});
