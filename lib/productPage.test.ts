import { describe, expect, it } from "vitest";
import type { Catalog, DocumentListing, ProductPage } from "./catalog";
import type { Make } from "./schemas/records";
import type IaFile from "./types/IaFile";
import { goesWith, groupDocuments, SIMILAR, similarProducts } from "./productPage";

const file = (title: string, author?: string) => ({ title, author }) as IaFile;

const page = (
  id: string,
  { type = "film-cameras", styles, documents = [], related = [] }:
    { type?: string; styles?: string[]; documents?: string[]; related?: string[] } = {},
) =>
  ({ id, title: id, make: { id: id.split("/")[0] }, type: { slug: type }, product: { styles }, documents, related }) as unknown as ProductPage;
const catalog = (pages: ProductPage[], listedBy: Record<string, DocumentListing> = {}) =>
  ({
    products: Object.fromEntries(pages.map((p) => [p.id, p])),
    listedBy,
    makeTypes: pages.map(({ make, type }) => ({
      make,
      type,
      products: pages.filter((p) => p.make.id === make.id && p.type.slug === type.slug),
    })),
  }) as unknown as Catalog;
const ids = (pages: ProductPage[]) => pages.map((p) => p.id);

describe("groupDocuments", () => {
  const make = { name: "Voigtländer", aliases: ["Zeiss Ikon Voigtländer"] } as Make;
  const group = (ia: Record<string, IaFile>) => {
    const { fromMake, independent } = groupDocuments(Object.keys(ia), make, ia);
    return [fromMake, independent].map((files) => files.map((f) => f.title));
  };

  it("puts the make's own documents apart from everyone else's, each by title", () => {
    expect(
      group({
        a: file("Service Note", "Rick Oleson"),
        b: file("Part 10", "Voigtländer"),
        c: file("Part 2", "Voigtländer"),
        d: file("Article", "SPT Journal"),
      }),
    ).toEqual([["Part 2", "Part 10"], ["Article", "Service Note"]]);
  });

  it("knows the make by its other names, whatever the case or accents", () => {
    expect(group({ a: file("A", "zeiss ikon voigtlander"), b: file("B", "VOIGTLANDER ") })).toEqual([["A", "B"], []]);
  });

  it("doesn't say a document with no author is the make's", () => {
    expect(group({ a: file("A"), b: file("B", "Voigtländer Club") })).toEqual([[], ["A", "B"]]);
  });
});

describe("goesWith", () => {
  const f3 = page("nikon/f3", { documents: ["f3-manual"], related: ["md4-manual", "de2-diagram"] });
  const md4 = page("nikon/md-4", { documents: ["md4-manual"] });
  const de2 = page("nikon/de-2", { documents: ["de2-diagram"] });
  const all = catalog([f3, md4, de2], {
    "f3-manual": { documents: ["nikon/f3"], related: [] },
    "md4-manual": { documents: ["nikon/md-4"], related: ["nikon/f3"] },
    "de2-diagram": { documents: ["nikon/de-2"], related: ["nikon/f3"] },
  });

  it("lists a body's accessories, and the bodies an accessory fits", () => {
    expect(ids(goesWith(f3, all))).toEqual(["nikon/de-2", "nikon/md-4"]);
    expect(ids(goesWith(md4, all))).toEqual(["nikon/f3"]);
  });

  it("never lists the product itself, or one twice", () => {
    const body = page("nikon/f3", { documents: ["both"], related: ["both"] });
    const listing = { both: { documents: ["nikon/f3", "nikon/md-4"], related: ["nikon/f3", "nikon/md-4"] } };
    expect(ids(goesWith(body, catalog([body, md4], listing)))).toEqual(["nikon/md-4"]);
  });
});

describe("similarProducts", () => {
  const f3 = page("nikon/f3", { styles: ["slr"] });

  it("lists the make's others of the type and style, the most documented first", () => {
    const others = [
      page("nikon/f2", { styles: ["slr"], documents: ["a"] }),
      page("nikon/f", { styles: ["slr", "half-frame"], documents: ["b", "c"] }),
      page("nikon/fe", { styles: ["slr"] }),
      page("nikon/35ti", { styles: ["compact"], documents: ["d"] }),
      page("nikon/d1", { type: "digital-cameras", styles: ["slr"], documents: ["e"] }),
      page("canon/f-1", { styles: ["slr"], documents: ["f"] }),
    ];
    expect(ids(similarProducts(f3, catalog([f3, ...others])))).toEqual(["nikon/f", "nikon/f2"]);
  });

  it("goes by type alone for a product with no style, and stops at a few", () => {
    const flash = page("nikon/sb-0", { type: "flashes" });
    const others = Array.from({ length: SIMILAR + 2 }, (_, i) => page(`nikon/sb-${i + 1}`, { type: "flashes", documents: ["a"] }));
    expect(similarProducts(flash, catalog([flash, ...others]))).toHaveLength(SIMILAR);
  });
});
