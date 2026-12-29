import { describe, expect, it } from "vitest";
import { applyFilters, describeSearch, readState, searchUrl, writeState } from "./filters";
import { createSearcher } from "./search";
import { testIndex } from "./testIndex";

const index = testIndex();
const searcher = createSearcher(index);
const filtered = (address: string) => {
  const state = readState(address);
  return applyFilters(searcher.search(state.query), state, index);
};
const group = (address: string, key: string) => filtered(address).groups.find((g) => g.key === key);

describe("the address", () => {
  it("round-trips a filtered search", () => {
    const address = "?q=nikon+f3&show=products&type=film-cameras&type=lenses&make=nikon&film=35mm&sort=name";
    expect(writeState(readState(address))).toBe(address);
  });

  it("is empty without a search, and ignores a wrong show", () => {
    expect(writeState(readState("?q=&show=nonsense&sort=nonsense"))).toBe("");
  });
});

describe("applyFilters", () => {
  it("leaves results alone with none chosen", () => {
    const { makes, products, documents } = filtered("?q=nikon");
    expect([makes.length, products.length, documents.length]).toEqual([1, 4, 3]);
  });

  it("shows only products or only documents", () => {
    expect(filtered("?q=nikon&show=products").documents).toEqual([]);
    expect(filtered("?q=nikon&show=documents").products).toEqual([]);
    expect(filtered("?q=nikon&show=documents").makes).toEqual([]);
  });

  it("matches any value within a filter, and every filter", () => {
    expect(filtered("?type=film-cameras&type=light-meters").products).toHaveLength(5);
    expect(filtered("?type=film-cameras&mount=nikon-f").products.map((p) => p.model).sort()).toEqual(["F", "F3"]);
  });

  it("finds only products by style, film or mount, which documents don't have", () => {
    expect(filtered("?film=35mm").products).toHaveLength(3);
    for (const address of ["?film=35mm", "?style=slr", "?mount=nikon-f", "?film=35mm&show=documents"]) {
      expect(filtered(address).documents).toEqual([]);
      expect(filtered(address).products.length).toBeGreaterThan(0);
    }
    // and counts only them
    expect(group("?type=film-cameras", "style")!.options.map((o) => o.count)).toEqual([3, 1]);
    expect(group("?show=documents&type=film-cameras", "style")).toBeUndefined();
  });

  it("filters documents by make and type together on one product they cover", () => {
    const index = testIndex();
    index.documents.push({ id: "both", title: "Canon camera and Nikon lens", type: "article", products: [4, 2] });
    const titles = (address: string) =>
      applyFilters(createSearcher(index).search(""), readState(address), index).documents.map((d) => d.title);
    expect(titles("?make=nikon")).toContain("Canon camera and Nikon lens");
    expect(titles("?make=nikon&type=lenses")).toEqual(["Canon camera and Nikon lens"]);
    expect(titles("?make=nikon&type=film-cameras")).not.toContain("Canon camera and Nikon lens");
  });

  it("filters by kind of document", () => {
    expect(filtered("?doc=parts-list")).toMatchObject({
      products: [{ model: "F3" }],
      documents: [{ title: "Nikon F3 Parts List" }],
    });
  });

  it("counts what each value would show, whatever else its filter has chosen", () => {
    const counts = (address: string) =>
      group(address, "type")!.options.map((o) => [o.value, o.count, o.chosen]);
    expect(counts("?show=products")).toEqual([
      ["film-cameras", 4, false],
      ["lenses", 2, false],
      ["light-meters", 1, false],
    ]);
    expect(counts("?show=products&type=lenses")).toContainEqual(["film-cameras", 4, false]);
  });

  it("leaves out a filter with one value, unless it's chosen", () => {
    expect(group("?q=nikon+f3", "film")).toBeUndefined();
    expect(group("?q=nikon+f3&film=35mm", "film")!.options).toHaveLength(1);
  });

  it("offers styles once the results are of one product type", () => {
    expect(group("", "style")).toBeUndefined();
    expect(group("?type=film-cameras", "style")!.options.map((o) => o.label)).toEqual(["SLR", "TLR"]);
    // The 105mm has none
    expect(group("?type=lenses", "style")!.options.map((o) => o.label)).toEqual(["Standard", "Other"]);
    expect(filtered("?type=lenses&style=other").products.map((p) => p.model)).toEqual(["Nikkor 105mm f/3.5"]);
  });

  it("filters by make, products and the documents that cover them", () => {
    const { products, documents } = filtered("?make=canon");
    expect(products.map((p) => p.model)).toEqual(["AE-1"]);
    expect(documents.map((d) => d.title).sort()).toEqual(["Canon AE-1 Service Manual", "Repairing SLRs"]);
  });

  it("sorts by name, or lenses by focal length with those that don't say last", () => {
    expect(filtered("?type=film-cameras&sort=name").products.map((p) => p.model)).toEqual(["AE-1", "F", "F3", "Brillant"]);
    expect(filtered("?type=film-cameras&sort=name").documents[0].title).toBe("Canon AE-1 Service Manual");
    const index = testIndex();
    index.products.unshift({ id: "nikon/x", make: 0, model: "Mystery", type: "lenses" });
    index.products.push({ id: "nikon/y", make: 0, model: "50mm f/1.2", type: "lenses", focalLength: [50, 50], maxAperture: 1.2 });
    const state = readState("?type=lenses&sort=focal-length");
    const { products, lenses } = applyFilters(createSearcher(index).search(""), state, index);
    expect(products.map((p) => p.model)).toEqual(["50mm f/1.2", "Nikkor 50mm f/1.4", "Nikkor 105mm f/3.5", "Mystery"]);
    expect(lenses).toBe(true);
    expect(filtered("?make=nikon").lenses).toBe(false);
  });
});

describe("searchUrl", () => {
  it("links to everything passing some filters", () => {
    expect(searchUrl({ type: "film-cameras", style: "tlr" })).toBe("/search/?type=film-cameras&style=tlr");
    expect(searchUrl({ type: "lenses", mount: "nikon-f", sort: "focal-length" })).toBe(
      "/search/?type=lenses&mount=nikon-f&sort=focal-length",
    );
  });
});

describe("describeSearch", () => {
  const title = (address: string) => describeSearch(readState(address), index).title;

  it("is what was typed, whatever the filters", () => {
    expect(title("?q=nikon&type=lenses")).toBe("Results for “nikon”");
  });

  it("names a search with nothing typed by its filters", () => {
    expect(describeSearch(readState("?type=film-cameras&style=tlr"), index)).toEqual({
      title: "Twin-lens reflex cameras",
      description: "Two lenses",
    });
    expect(title("?type=lenses&mount=nikon-f")).toBe("Lenses · Nikon F mount");
    expect(title("?make=nikon&type=film-cameras&film=120")).toBe("Nikon · Film cameras · 120");
    expect(title("?type=lenses&style=other")).toBe("Other lenses");
    expect(title("?type=lenses&type=film-cameras")).toBe("Search");
    expect(title("?style=nonsense")).toBe("Search");
  });
});
