import { describe, it, expect } from "vitest";
import type { IndexedProduct } from "@shared/contentIndex";
import { searchProducts } from "./search";

const product = (id: string, model: string, aliases: string[] = []): IndexedProduct => {
  const make = id.split("/")[0];
  return {
    id, make, makeName: make === "nikon" ? "Nikon" : "Voigtländer", model, aliases,
    productType: "film-cameras", relatedLinks: [], documents: [], related: [],
  };
};

const makes = [
  { id: "nikon", name: "Nikon", aliases: ["Nikkormat"] },
  { id: "voigtlander", name: "Voigtländer", aliases: [] },
];
const products = [
  product("nikon/f55", "F55", ["N55"]),
  product("nikon/fe", "FE"),
  product("voigtlander/bessa-r", "Bessa R"),
];

describe("searchProducts", () => {
  it("lists every make with its products for an empty query", () => {
    expect(searchProducts(makes, products, "").map((g) => [g.make.id, g.products.length])).toEqual([
      ["nikon", 2],
      ["voigtlander", 1],
    ]);
  });

  it("finds a product by model or alias, keeping only matching products", () => {
    expect(searchProducts(makes, products, "n55").map((g) => g.products.map((p) => p.id))).toEqual([
      ["nikon/f55"],
    ]);
    expect(searchProducts(makes, products, "nikon fe")[0].products.map((p) => p.id)).toEqual(["nikon/fe"]);
  });

  it("keeps all of a make's products when its name or an alias matches, ignoring accents", () => {
    expect(searchProducts(makes, products, "voigtlander")[0].products).toHaveLength(1);
    expect(searchProducts(makes, products, "nikkormat")[0].products).toHaveLength(2);
  });

  it("finds nothing for an unknown word", () => {
    expect(searchProducts(makes, products, "zeiss")).toEqual([]);
  });
});
