import { describe, expect, it } from "vitest";
import type { Catalog, ProductPage } from "./catalog";
import { fileTrail, MORE, moreDocuments } from "./filePage";
import type IaFile from "./types/IaFile";

const file = (id: string, extra: Partial<IaFile> = {}) => ({ id, title: id, ...extra }) as IaFile;
const f3 = (documents: string[] = []) =>
  ({
    id: "nikon/f3",
    title: "Nikon F3",
    url: "/products/nikon/f3/",
    make: { id: "nikon", name: "Nikon", aliases: [] },
    type: { slug: "film-cameras", label: "Film cameras" },
    product: { model: "F3" },
    documents,
  }) as unknown as ProductPage;
const catalog = (page: ProductPage) => ({ products: { [page.id]: page } }) as unknown as Catalog;
const publications = { "spt-journal": { id: "spt-journal", title: "SPT Journal", description: "", url: "/publications/spt-journal/" } };
const library = { url: "/library/", documents: ["bellows"] };
const trail = (f: IaFile) => fileTrail(f, catalog(f3()), publications, library)?.map((c) => c.url);

describe("fileTrail", () => {
  it("goes through the first product it covers", () => {
    expect(trail(file("a", { products: ["nikon/f3", "nikon/f2"] }))).toEqual([
      "/film-cameras/",
      "/film-cameras/nikon/",
      "/products/nikon/f3/",
    ]);
  });

  it("goes through its publication, even when an issue lists products", () => {
    expect(trail(file("a", { publication: "spt-journal", products: ["nikon/f3"] }))).toEqual([
      "/publications/",
      "/publications/spt-journal/",
    ]);
  });

  it("goes through the Library, or nowhere", () => {
    expect(trail(file("bellows", { products: [] }))).toEqual(["/library/"]);
    expect(trail(file("a"))).toBeUndefined();
  });
});

describe("moreDocuments", () => {
  const more = (f: IaFile, files: IaFile[]) =>
    moreDocuments(f, catalog(f3(files.map((x) => x.id))), Object.fromEntries(files.map((x) => [x.id, x])));

  it("lists its product's others, the make's own first, without itself", () => {
    const manual = file("manual", { author: "Nikon", products: ["nikon/f3"] });
    const others = [file("article", { author: "SPT Journal" }), manual, file("parts", { author: "Nikon" })];
    expect(more(manual, others)?.files.map((f) => f.id)).toEqual(["parts", "article"]);
  });

  it("stops at a row of them", () => {
    const files = Array.from({ length: MORE + 3 }, (_, i) => file(`f${i}`, { products: ["nikon/f3"] }));
    expect(more(files[0], files)?.files).toHaveLength(MORE);
  });

  it("is nothing for the only document, or one about no product", () => {
    const only = file("only", { products: ["nikon/f3"] });
    expect(more(only, [only])).toBeUndefined();
    expect(more(file("bellows", { products: [] }), [only])).toBeUndefined();
  });
});
