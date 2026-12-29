import { describe, expect, it } from "vitest";
import { createSearcher } from "./search";
import { testIndex } from "./testIndex";

const searcher = createSearcher(testIndex());
const products = (query: string) => searcher.search(query).products.map((p) => `${p.make} ${p.model}`);
const documents = (query: string) => searcher.search(query).documents.map((d) => d.title);

describe("search", () => {
  it("puts the product named in full first", () => {
    expect(products("nikon f")[0]).toBe("Nikon F");
    expect(products("nikon f3")).toEqual(["Nikon F3"]);
  });

  it("finds a make by its name or another name, with its products", () => {
    expect(searcher.search("nikon").makes).toEqual([{ url: "/products/nikon/", name: "Nikon", products: 4 }]);
    expect(searcher.search("nippon kogaku").makes[0].name).toBe("Nikon");
    expect(products("nippon")).toHaveLength(4);
  });

  it("finds products by model, other name, accentless name and specs", () => {
    expect(products("ae1")).toEqual(["Canon AE-1"]);
    expect(products("luna pro")).toEqual(["Gossen Lunasix"]);
    expect(products("voigtlander")).toEqual(["Voigtländer Brillant"]);
    expect(products("tlr 120")).toEqual(["Voigtländer Brillant"]);
    expect(products("50/1.4")).toEqual(["Nikon Nikkor 50mm f/1.4"]);
  });

  it("lists those with more documents first when they match equally", () => {
    expect(products("nikon slr")).toEqual(["Nikon F3", "Nikon F"]);
  });

  it("counts the documents that cover a product", () => {
    expect(searcher.search("canon ae-1").products[0]).toMatchObject({
      url: "/products/canon/ae-1/",
      documents: 2,
      docTypes: ["service-manual", "article"],
    });
  });

  it("uses the kind of document asked for only to order documents", () => {
    expect(products("nikon f3 parts list")).toEqual(["Nikon F3"]);
    expect(documents("nikon f3 parts list")).toEqual(["Nikon F3 Parts List", "Nikon F3 Service Manual"]);
    expect(searcher.search("service manual").products).toEqual([]);
    expect(documents("service manual").sort()).toEqual(["Canon AE-1 Service Manual", "Nikon F3 Service Manual"]);
  });

  it("finds documents by title, author, and the products they cover", () => {
    expect(documents("bellows")).toEqual(["Making Bellows"]);
    expect(documents("romney")).toEqual(["Repairing SLRs"]);
    expect(documents("canon")).toContain("Repairing SLRs");
    expect(documents("light meter")).toEqual(["Gossen Lunasix Article"]);
  });

  it("tries nearly the same spelling only when nothing matches", () => {
    expect(searcher.search("nikon").misspelled).toBe(false);
    const { makes, misspelled } = searcher.search("voightlander");
    expect(misspelled).toBe(true);
    expect(makes[0].name).toBe("Voigtländer");
  });

  it("finds nothing for nonsense and everything for nothing", () => {
    const nonsense = searcher.search("zzzz");
    expect([nonsense.makes, nonsense.products, nonsense.documents]).toEqual([[], [], []]);
    expect(products("")).toHaveLength(7);
    expect(documents("")).toHaveLength(6);
  });

  it("ignores words like camera", () => {
    expect(products("nikon f3 camera")).toEqual(["Nikon F3"]);
  });
});

describe("exactProduct", () => {
  it("is the page of the one product named in full", () => {
    expect(searcher.exactProduct("nikon f3")).toBe("/products/nikon/f3/");
    expect(searcher.exactProduct("Canon AE1")).toBe("/products/canon/ae-1/");
    expect(searcher.exactProduct("gossen luna-pro")).toBe("/products/gossen/lunasix/");
  });

  it("is nothing for a make, a part of a name, or nothing typed", () => {
    expect(searcher.exactProduct("nikon")).toBeUndefined();
    expect(searcher.exactProduct("f3")).toBeUndefined();
    expect(searcher.exactProduct("")).toBeUndefined();
  });

  it("is nothing when two products share the name", () => {
    const index = testIndex();
    index.products.push({ id: "nikon/f3-lens", make: 0, model: "F-3", type: "lenses" });
    expect(createSearcher(index).exactProduct("nikon f3")).toBeUndefined();
  });
});
