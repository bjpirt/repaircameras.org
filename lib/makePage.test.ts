import { describe, expect, it } from "vitest";
import { buildCatalog } from "./catalog";
import type { Document } from "./documents";
import { layOutMake, layOutMakeType, makeSummary } from "./makePage";
import type { Product } from "./schemas/records";

const types = [
  { slug: "film-cameras", label: "Film cameras" },
  { slug: "lenses", label: "Lenses" },
  { slug: "flashes", label: "Flashes" },
];
const style = (slug: string, label: string) => ({ slug, label, title: label, description: label });
const taxonomy = {
  styles: [
    { productType: "film-cameras", styles: [style("slr", "SLR"), style("half-frame", "Half-frame"), style("tlr", "TLR")] },
    { productType: "lenses", styles: [style("zoom", "Zoom")] },
  ],
};
const product = (model: string, productType: string, styles?: string[]): Product => ({
  id: `nikon/${model}`, model, productType, styles, make: "nikon", aliases: [], relatedLinks: [], troubleshooting: [], body: "",
});
const doc = (id: string, ...products: string[]): Document => ({
  id, products: products.map((p) => `nikon/${p}`), related: [], docType: "article",
  entry: { identifier: id, file: `${id}.pdf`, title: id },
});
const layOut = (products: Product[], documents: Document[] = []) => {
  const nikon = { id: "nikon", name: "Nikon", aliases: [], body: "" };
  const records = { makes: { nikon }, products: Object.fromEntries(products.map((p) => [p.id, p])) };
  return layOutMake(buildCatalog(records, types, documents).makes[0], taxonomy);
};
const models = (list: { products: { product: Product }[] }) => list.products.map((p) => p.product.model);
const many = (n: number, type: string, styles?: string[]) =>
  Array.from({ length: n }, (_, i) => product(`${type}${i + 1}`, type, styles));

describe("layOutMake", () => {
  it("shows 12 products or fewer in one list a type, most documented first", () => {
    const layout = layOut(
      [product("F", "film-cameras", ["slr"]), product("F2", "film-cameras", ["slr"]), product("SB-1", "flashes")],
      [doc("a", "F2"), doc("b", "F2", "SB-1")],
    );
    expect(layout).toMatchObject({ few: true, products: 3, documents: 2 });
    expect(layout.sections.map((s) => [s.title, s.url, s.count])).toEqual([
      ["Film cameras", "/film-cameras/nikon/", 2],
      ["Flashes", "/flashes/nikon/", 1],
    ]);
    expect(layout.sections[0].lists).toHaveLength(1);
    expect(models(layout.sections[0].lists[0])).toEqual(["F2", "F"]);
    expect(layOut(many(12, "flashes")).few).toBe(true);
    expect(layOut(many(13, "flashes")).few).toBe(false);
  });

  it("splits a type with more by style, a product with two being under each", () => {
    const layout = layOut([
      ...many(13, "film-cameras", ["slr"]),
      product("S3M", "film-cameras", ["slr", "half-frame"]),
      product("Mystery", "film-cameras"),
      product("Zoom", "lenses", ["zoom"]),
    ]);
    const [cameras, lenses] = layout.sections;
    expect(cameras.count).toBe(15);
    expect(cameras.lists.map((l) => [l.id, l.style, l.products.length])).toEqual([
      ["film-cameras-slr", "SLR", 14],
      ["film-cameras-half-frame", "Half-frame", 1],
      ["film-cameras-other", "Other", 1],
    ]);
    // Too few to split
    expect(lenses.lists).toMatchObject([{ id: "lenses", style: undefined }]);
  });

  it("links to a search for all of a list longer than the page shows", () => {
    const [cameras, lenses, flashes] = layOut([
      ...many(13, "film-cameras", ["slr"]),
      ...many(13, "lenses", ["zoom"]),
      ...many(13, "flashes"),
      product("TLR", "film-cameras", ["tlr"]),
    ]).sections;
    expect(cameras.lists.map((l) => l.all)).toEqual([
      "/search/?type=film-cameras&style=slr&make=nikon&sort=name",
      undefined,
    ]);
    expect(lenses.lists[0].all).toBe("/search/?type=lenses&style=zoom&make=nikon&sort=focal-length");
    expect(flashes.lists[0].all).toBe("/search/?type=flashes&make=nikon&sort=name");
  });
});

describe("layOutMakeType", () => {
  const layOutType = (products: Product[]) => {
    const nikon = { id: "nikon", name: "Nikon", aliases: [], body: "" };
    const records = { makes: { nikon }, products: Object.fromEntries(products.map((p) => [p.id, p])) };
    return layOutMakeType(buildCatalog(records, types, []).makeTypes[0], taxonomy);
  };

  it("lays out one type's products, going by how many of them there are", () => {
    const few = layOutType([product("F", "film-cameras", ["slr"]), ...many(13, "lenses")]);
    expect(few).toMatchObject({ few: true, products: 1, sections: [{ id: "film-cameras", url: undefined }] });
    const { few: isFew, sections } = layOutType([...many(13, "film-cameras", ["slr"]), product("T", "film-cameras", ["tlr"])]);
    expect(isFew).toBe(false);
    expect(sections).toHaveLength(1);
    expect(sections[0].lists.map((l) => l.style)).toEqual(["SLR", "TLR"]);
  });
});

describe("makeSummary", () => {
  const layout = (products: number, documents: number) => ({ few: true, sections: [], products, documents });

  it("counts documents and products, and gives the make's other names", () => {
    expect(makeSummary(layout(183, 257), ["Nikkormat", "Nikkorex", "Nikonos"])).toBe(
      "257 documents for 183 products · also Nikkormat, Nikkorex and Nikonos",
    );
    expect(makeSummary(layout(1, 1), ["Univex"])).toBe("1 document for 1 product · also Univex");
    expect(makeSummary(layout(0, 0), [])).toBe("Nothing here yet");
  });
});
