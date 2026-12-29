import { describe, expect, it } from "vitest";
import { buildBrowse, countLine, specLines } from "./browse";
import { buildCatalog } from "./catalog";
import type { Document } from "./documents";
import type { Make, Product } from "./schemas/records";

const types = [
  { slug: "film-cameras", label: "Film cameras" },
  { slug: "lenses", label: "Lenses" },
  { slug: "darkroom", label: "Darkroom Equipment" },
];
const style = (slug: string, label: string) => ({ slug, label, title: `${label} title`, description: `${label} text` });
const taxonomy = {
  styles: [
    { productType: "film-cameras", styles: [style("slr", "SLR"), style("tlr", "TLR"), style("stereo", "Stereo")] },
    { productType: "lenses", styles: [style("standard", "Standard"), style("zoom", "Zoom"), style("macro", "Macro")] },
  ],
  film: [
    { slug: "35mm", label: "35mm", productTypes: ["film-cameras"] },
    { slug: "120", label: "120", productTypes: ["film-cameras"] },
  ],
  mounts: [
    { slug: "nikon-f", label: "Nikon F", note: "Every generation" },
    { slug: "m42", label: "M42" },
    { slug: "canon-fd", label: "Canon FD" },
  ],
};

const make = (id: string, name: string): Make => ({ id, name, aliases: [], body: "" });
const product = (id: string, model: string, productType: string, extra: Partial<Product> = {}): Product => ({
  id, model, productType, make: id.split("/")[0], aliases: [], relatedLinks: [], troubleshooting: [], body: "", ...extra,
});
const doc = (id: string, products: string[]): Document => ({
  id, products, related: [], docType: "repair-manual",
  entry: { identifier: `repaircameras-${id}`, file: `${id}.pdf`, title: id },
});
const prime = (mm: number) => ({ min: mm, max: mm });

const all = [
  product("nikon/f2", "F2", "film-cameras", { styles: ["slr"], film: ["35mm"], mounts: ["nikon-f"] }),
  product("nikon/fm", "FM", "film-cameras", { styles: ["slr"], film: ["35mm"], mounts: ["nikon-f"] }),
  product("nikon/mystery", "Mystery", "film-cameras"),
  product("canon/ae-1", "AE-1", "film-cameras", { styles: ["slr"], film: ["35mm"], mounts: ["canon-fd"] }),
  product("bronica/s2", "S2", "film-cameras", { styles: ["slr"], film: ["120"] }),
  product("nikon/105", "Micro 105mm", "lenses", { styles: ["macro"], mounts: ["nikon-f"], focalLength: prime(105), maxAperture: 2.8 }),
  product("nikon/50-2", "50mm f/2", "lenses", { styles: ["standard"], mounts: ["nikon-f"], focalLength: prime(50), maxAperture: 2 }),
  product("nikon/50-14", "50mm f/1.4", "lenses", { styles: ["standard"], mounts: ["nikon-f"], focalLength: prime(50), maxAperture: 1.4 }),
  product("nikon/unknown", "Another", "lenses", { styles: ["standard"], mounts: ["nikon-f"] }),
  product("vivitar/zoom", "Macro Zoom", "lenses", { styles: ["zoom", "macro"], mounts: ["nikon-f", "m42"], focalLength: { min: 35, max: 85 } }),
  product("canon/tank", "Tank", "darkroom"),
];
const catalog = buildCatalog(
  {
    makes: { nikon: make("nikon", "Nikon"), canon: make("canon", "Canon"), bronica: make("bronica", "Bronica"), vivitar: make("vivitar", "Vivitar") },
    products: Object.fromEntries(all.map((p) => [p.id, p])),
  },
  types,
  [doc("a", ["canon/ae-1"]), doc("b", ["canon/ae-1", "nikon/fm"]), doc("c", ["nikon/50-2"])],
);
const browse = buildBrowse(catalog, taxonomy);
const type = (slug: string) => browse.types.find((t) => t.page.type.slug === slug)!;

describe("type pages", () => {
  it("link to a search for each style that has products, and for those with none", () => {
    expect(type("film-cameras").styles).toEqual([
      { label: "SLR", url: "/search/?type=film-cameras&style=slr", count: 4, examples: ["Canon AE-1", "Nikon FM", "Bronica S2"] },
      { label: "Other", url: "/search/?type=film-cameras&style=other", count: 1, examples: ["Nikon Mystery"] },
    ]);
    expect(type("lenses").styles[0].url).toBe("/search/?type=lenses&style=standard&sort=focal-length");
  });

  it("link to a search for each film and lens mount, and to the makes' pages", () => {
    expect(type("film-cameras").film[1]).toEqual({ label: "120", url: "/search/?type=film-cameras&film=120", count: 1 });
    expect(type("film-cameras").mounts).toEqual([]);
    expect(type("film-cameras").makes).toContainEqual({ label: "Nikon", url: "/film-cameras/nikon/", count: 3 });
    expect(type("lenses").mounts).toEqual([
      { label: "Nikon F", url: "/search/?type=lenses&mount=nikon-f&sort=focal-length", count: 5 },
      { label: "M42", url: "/search/?type=lenses&mount=m42&sort=focal-length", count: 1 },
    ]);
  });

  it("list the most documented products, only of those with documents", () => {
    expect(type("film-cameras").mostDocumented.map((p) => p.title)).toEqual(["Canon AE-1", "Nikon FM"]);
    expect(type("darkroom")).toMatchObject({ styles: [], mostDocumented: [] });
  });
});

describe("countLine", () => {
  it("counts products and their makes", () => {
    expect(countLine(type("film-cameras").products, "Film cameras")).toBe("5 film cameras from 3 makes");
    expect(countLine(type("darkroom").products, "Darkroom Equipment")).toBe("1 product from 1 make");
    expect(countLine(type("lenses").products, "Darkroom Equipment")).toBe("5 products from 2 makes");
  });
});

describe("specLines", () => {
  const lines = (id: string) => specLines(catalog.products[id], browse, taxonomy);

  it("links a body to its style and the lenses that fit it", () => {
    expect(lines("nikon/f2")).toEqual([
      { label: "Style", values: [{ text: "SLR", url: "/search/?type=film-cameras&style=slr" }] },
      { label: "Film", values: [{ text: "35mm", url: "/search/?type=film-cameras&film=35mm" }] },
      { label: "Lens mount", values: [{ text: "Nikon F" }] },
      { label: "Lenses", values: [{ text: "For the Nikon F mount", url: "/search/?type=lenses&mount=nikon-f&sort=focal-length" }] },
    ]);
    // No lenses for it, so nothing to link to
    expect(lines("canon/ae-1").map((l) => l.label)).toEqual(["Style", "Film", "Lens mount"]);
  });

  it("gives a lens's mounts, focal length and aperture", () => {
    expect(lines("vivitar/zoom").slice(1)).toEqual([
      { label: "Lens mount", values: [{ text: "Nikon F", url: "/search/?type=lenses&mount=nikon-f&sort=focal-length" }, { text: "M42", url: "/search/?type=lenses&mount=m42&sort=focal-length" }] },
      { label: "Focal length", values: [{ text: "35–85mm" }] },
    ]);
    expect(lines("nikon/50-14").slice(2)).toEqual([
      { label: "Focal length", values: [{ text: "50mm" }] },
      { label: "Maximum aperture", values: [{ text: "f/1.4" }] },
    ]);
  });

  it("is empty for a product with none", () => {
    expect(lines("canon/tank")).toEqual([]);
  });
});
