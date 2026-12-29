import { describe, expect, it } from "vitest";
import { applyFilters, readState, writeState } from "./filters";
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
    const address = "?q=nikon+f3&show=products&type=film-cameras&type=lenses&film=35mm";
    expect(writeState(readState(address))).toBe(address);
  });

  it("is empty without a search, and ignores a wrong show", () => {
    expect(writeState(readState("?q=&show=nonsense"))).toBe("");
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

  it("filters documents by the products they cover", () => {
    expect(filtered("?film=35mm").documents.map((d) => d.title)).not.toContain("Making Bellows");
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
  });
});
