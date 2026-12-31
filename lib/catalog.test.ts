import { describe, it, expect } from "vitest";
import { buildCatalog } from "./catalog";
import type { Make, Product } from "./schemas/records";
import type { Document } from "./documents";
import type { ProductType } from "./schemas/taxonomy";

const types: ProductType[] = [
  { slug: "film-cameras", label: "Film cameras" },
  { slug: "lenses", label: "Lenses" },
  { slug: "flashes", label: "Flashes" },
];

const make = (id: string, name: string): Make => ({ id, name, aliases: [], body: "" });
const product = (id: string, model: string, productType = "film-cameras"): Product => ({
  id, model, productType, make: id.split("/")[0], aliases: [], relatedLinks: [], troubleshooting: [], body: "",
});
const doc = (id: string, products: string[], related: string[] = []): Document => ({
  id, products, related, docType: "repair-manual",
  entry: { identifier: `repaircameras-${id}`, file: `${id}.pdf`, title: id },
});

const records = {
  makes: { nikon: make("nikon", "Nikon"), canon: make("canon", "Canon") },
  products: {
    "nikon/f2": product("nikon/f2", "F2"),
    "nikon/fm": product("nikon/fm", "FM"),
    "nikon/139": product("nikon/139", "139"),
    "nikon/35": product("nikon/35", "35"),
    "nikon/nikkor-50mm": product("nikon/nikkor-50mm", "Nikkor 50mm", "lenses"),
    "canon/f-1": product("canon/f-1", "F-1"),
  },
};

describe("buildCatalog", () => {
  const catalog = buildCatalog(records, types, [
    doc("nikon-f2-repair-manual", ["nikon/f2"]),
    doc("nikon-md-3-manual", ["nikon/f2", "nikon/fm"]),
    doc("nikon-md-12-manual", [], ["nikon/fm"]),
  ]);

  it("gives each product its page, title and the documents that list it", () => {
    expect(catalog.products["nikon/f2"]).toMatchObject({
      url: "/products/nikon/f2/",
      title: "Nikon F2",
      documents: ["nikon-f2-repair-manual", "nikon-md-3-manual"],
    });
    expect(catalog.products["nikon/fm"].documents).toEqual(["nikon-md-3-manual"]);
    expect(catalog.products["nikon/fm"].related).toEqual(["nikon-md-12-manual"]);
    expect(catalog.products["nikon/f2"].related).toEqual([]);
    expect(catalog.products["canon/f-1"].documents).toEqual([]);
    expect(catalog.products["nikon/nikkor-50mm"].url).toBe("/products/nikon/nikkor-50mm/");
  });

  it("gives each document the products listing it, by title in natural order", () => {
    const { listedBy } = buildCatalog(records, types, [
      doc("many", ["nikon/fm", "nikon/139", "canon/f-1", "nikon/35"], ["nikon/f2"]),
      doc("general", []),
    ]);
    expect(listedBy).toEqual({
      many: { documents: ["canon/f-1", "nikon/35", "nikon/139", "nikon/fm"], related: ["nikon/f2"] },
    });
  });

  it("lists a type's makes by name, and only types that have products", () => {
    expect(catalog.types.map((t) => [t.url, t.title, t.makes.map((m) => m.title)])).toEqual([
      ["/film-cameras/", "Film cameras", ["Canon", "Nikon"]],
      ["/lenses/", "Lenses", ["Nikon"]],
    ]);
  });

  it("lists a make's products of one type in natural order by model", () => {
    const nikonCameras = catalog.makeTypes.find((m) => m.url === "/film-cameras/nikon/")!;
    expect(nikonCameras.products.map((p) => p.product.model)).toEqual(["35", "139", "F2", "FM"]);
  });

  it("gives each make a page with its products grouped by type", () => {
    const nikon = catalog.makes.find((m) => m.url === "/products/nikon/")!;
    expect(nikon.types.map((t) => [t.type.slug, t.products.length])).toEqual([
      ["film-cameras", 4],
      ["lenses", 1],
    ]);
    expect(catalog.makes.map((m) => m.title)).toEqual(["Canon", "Nikon"]);
  });

  it("refuses a document listing a product with no record", () => {
    expect(() => buildCatalog(records, types, [doc("x", ["nikon/f3"])])).toThrow(
      "repaircameras-x lists product nikon/f3, which has no record in data/products/",
    );
    expect(() => buildCatalog(records, types, [doc("x", [], ["nikon/f3"])])).toThrow(
      "repaircameras-x lists related product nikon/f3, which has no record in data/products/",
    );
  });
});
