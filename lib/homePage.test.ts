import { describe, expect, it } from "vitest";
import { buildBrowse } from "./browse";
import { buildCatalog } from "./catalog";
import type { Document } from "./documents";
import { buildHomePage } from "./homePage";
import type { Product } from "./schemas/records";

const types = [
  { slug: "film-cameras", label: "Film cameras" },
  { slug: "lenses", label: "Lenses" },
  { slug: "cine-cameras", label: "Cine cameras" },
  { slug: "shutters", label: "Shutters" },
  { slug: "tools", label: "Tools" },
];
const style = (slug: string, label: string) => ({ slug, label, title: label });
const taxonomy = {
  styles: [
    { productType: "film-cameras", styles: [style("tlr", "TLR"), style("slr", "SLR"), style("stereo", "Stereo")] },
    { productType: "lenses", styles: [style("zoom", "Zoom")] },
  ],
  film: [{ slug: "16mm", label: "16mm", productTypes: ["cine-cameras"] }],
  mounts: [{ slug: "m42", label: "M42" }],
};
const product = (id: string, productType: string, extra: Partial<Product> = {}): Product => ({
  id, model: id.split("/")[1], productType, make: id.split("/")[0], aliases: [], relatedLinks: [], troubleshooting: [], body: "", ...extra,
});
const doc = (id: string, products: string[]): Document => ({
  id, products, related: [], docType: "article", entry: { identifier: id, file: `${id}.pdf`, title: id },
});

const build = (products: Product[], documents: Document[]) => {
  const ids = [...new Set(["empty", ...products.map((p) => p.make)])];
  const catalog = buildCatalog(
    {
      makes: Object.fromEntries(ids.map((id) => [id, { id, name: id.toUpperCase(), aliases: [], body: "" }])),
      products: Object.fromEntries(products.map((p) => [p.id, p])),
    },
    types,
    documents,
  );
  return buildHomePage(catalog, buildBrowse(catalog, taxonomy), documents.length);
};

describe("buildHomePage", () => {
  const home = build(
    [
      product("nikon/F", "film-cameras", { styles: ["slr"] }),
      product("nikon/F2", "film-cameras", { styles: ["slr"] }),
      product("rollei/T", "film-cameras", { styles: ["tlr"] }),
      product("rollei/Mystery", "film-cameras"),
      product("zeiss/Zoom", "lenses", { styles: ["zoom"], mounts: ["m42"] }),
      product("bolex/H16", "cine-cameras", { film: ["16mm"] }),
      product("compur/00", "shutters"),
      product("compur/0", "shutters"),
    ],
    [doc("a", ["nikon/F", "nikon/F2"]), doc("b", ["nikon/F2"]), doc("c", ["rollei/T"]), doc("general", [])],
  );

  it("has a card for each type, most products first, with links to its commonest styles", () => {
    expect(home.types.map((t) => [t.label, t.url, t.count])).toEqual([
      ["Film cameras", "/film-cameras/", 4],
      ["Shutters", "/shutters/", 2],
      ["Cine cameras", "/cine-cameras/", 1],
      ["Lenses", "/lenses/", 1],
    ]);
    // Neither those with no products nor "Other"
    expect(home.types[0].links.map((l) => [l.label, l.url])).toEqual([
      ["SLR", "/search/?type=film-cameras&style=slr"],
      ["TLR", "/search/?type=film-cameras&style=tlr"],
    ]);
  });

  it("links lenses by style, and types with no styles by film or make", () => {
    const labels = Object.fromEntries(home.types.map((t) => [t.label, t.links.map((l) => l.label)]));
    expect(labels).toMatchObject({ Lenses: ["Zoom"], "Cine cameras": ["16mm"], Shutters: ["COMPUR"] });
  });

  it("lists the makes with documents, most first, counting each document once", () => {
    expect(home.makes.map((m) => [m.label, m.count])).toEqual([["NIKON", 2], ["ROLLEI", 1]]);
  });

  it("counts everything, leaving out makes with no products", () => {
    expect(home).toMatchObject({ documents: 4, products: 8, allMakes: { url: "/products/", count: 5 } });
  });

  it("limits how many it shows", () => {
    const makes = Array.from({ length: 14 }, (_, i) => product(`make${i}/X`, "shutters"));
    const many = build(makes, makes.map((p) => doc(p.make, [p.id])));
    expect([many.types[0].links.length, many.makes.length]).toEqual([8, 12]);
  });

  it("gives the cards after the first row only a line of links", () => {
    const more = ["film-cameras", "lenses", "cine-cameras", "shutters", "tools"];
    // Each with fewer products than the last, all from different makes
    const products = more.flatMap((type, t) => Array.from({ length: 12 - t }, (_, i) => product(`make${i}/${type}`, type)));
    expect(build(products, []).types.map((t) => t.links.length)).toEqual([8, 8, 8, 8, 4]);
  });
});
