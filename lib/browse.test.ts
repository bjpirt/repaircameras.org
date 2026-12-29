import { describe, expect, it } from "vitest";
import { browseUrls, buildBrowse, countLine, specLines } from "./browse";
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
const stylePage = (url: string) => browse.styles.find((s) => s.url === url)!;
const mount = (slug: string) => browse.mounts.find((m) => m.slug === slug)!;
const outline = (page: { sections: { title: string; products: { page: { product: Product } }[] }[] }) =>
  page.sections.map((s) => [s.title, s.products.map((p) => p.page.product.model)]);

describe("style pages", () => {
  it("are built for the styles that have products, and for those with none", () => {
    expect(browseUrls(browse)).toEqual([
      "/film-cameras/styles/slr/",
      "/film-cameras/styles/other/",
      "/lenses/styles/standard/",
      "/lenses/styles/zoom/",
      "/lenses/styles/macro/",
      "/lenses/mounts/nikon-f/",
      "/lenses/mounts/m42/",
    ]);
    expect(stylePage("/film-cameras/styles/other/")).toMatchObject({ label: "Other", title: "Other film cameras" });
  });

  it("put the most documented make and product first, knowing their place in the A–Z", () => {
    const slr = stylePage("/film-cameras/styles/slr/");
    expect(outline(slr)).toEqual([["Canon", ["AE-1"]], ["Nikon", ["FM", "F2"]], ["Bronica", ["S2"]]]);
    expect(slr.sections.map((s) => s.second)).toEqual([1, 2, 0]);
    expect(slr.sections[1].products.map((p) => p.second)).toEqual([1, 0]);
    expect(slr.sections[1].url).toBe("/film-cameras/nikon/");
  });

  it("put lenses in order of focal length, then aperture, then those that don't say", () => {
    expect(outline(stylePage("/lenses/styles/standard/"))).toEqual([["Nikon", ["50mm f/1.4", "50mm f/2", "Another"]]]);
  });

  it("offer the filters that have a choice", () => {
    expect(stylePage("/film-cameras/styles/slr/").filters).toMatchObject([
      { key: "make", options: [{ label: "Bronica", count: 1 }, { label: "Canon", count: 1 }, { label: "Nikon", count: 2 }] },
      { key: "film", options: [{ value: "35mm", count: 3 }, { value: "120", count: 1 }] },
      { key: "mount", options: [{ value: "nikon-f", count: 2 }, { value: "canon-fd", count: 1 }] },
    ]);
    expect(stylePage("/lenses/styles/standard/").filters).toEqual([]);
  });

  it("give an example from each of the most documented makes", () => {
    expect(stylePage("/film-cameras/styles/slr/").examples).toEqual(["Canon AE-1", "Nikon FM", "Bronica S2"]);
  });
});

describe("mount pages", () => {
  it("list a mount's lenses under each of their styles, and the bodies that take it", () => {
    const nikon = mount("nikon-f");
    expect(outline(nikon)).toEqual([
      ["Standard", ["50mm f/1.4", "50mm f/2", "Another"]],
      ["Zoom", ["Macro Zoom"]],
      ["Macro", ["Macro Zoom", "Micro 105mm"]],
    ]);
    expect(nikon.lenses).toHaveLength(5);
    expect(outline({ sections: nikon.bodies })).toEqual([["Nikon", ["F2", "FM"]]]);
    expect(nikon.bodyCount).toBe(2);
  });

  it("aren't built for a mount with no lenses", () => {
    expect(mount("canon-fd")).toBeUndefined();
  });
});

describe("type pages", () => {
  it("link to styles, film searches, mounts and makes with their counts", () => {
    const cameras = type("film-cameras");
    expect(cameras.styles.map((s) => s.label)).toEqual(["SLR", "Other"]);
    expect(cameras.film[1]).toEqual({ label: "120", url: "/search/?show=products&type=film-cameras&film=120", count: 1 });
    expect(cameras.mounts).toEqual([]);
    expect(cameras.makes).toContainEqual({ label: "Nikon", url: "/film-cameras/nikon/", count: 3 });
    expect(type("lenses").mounts).toEqual([
      { label: "Nikon F", url: "/lenses/mounts/nikon-f/", count: 5 },
      { label: "M42", url: "/lenses/mounts/m42/", count: 1 },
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
      { label: "Style", values: [{ text: "SLR", url: "/film-cameras/styles/slr/" }] },
      { label: "Film", values: [{ text: "35mm" }] },
      { label: "Lens mount", values: [{ text: "Nikon F", url: undefined }] },
      { label: "Lenses", values: [{ text: "For the Nikon F mount", url: "/lenses/mounts/nikon-f/" }] },
    ]);
    // No lenses for it, so nothing to link to
    expect(lines("canon/ae-1").map((l) => l.label)).toEqual(["Style", "Film", "Lens mount"]);
  });

  it("gives a lens's mounts, focal length and aperture", () => {
    expect(lines("vivitar/zoom").slice(1)).toEqual([
      { label: "Lens mount", values: [{ text: "Nikon F", url: "/lenses/mounts/nikon-f/" }, { text: "M42", url: "/lenses/mounts/m42/" }] },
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
