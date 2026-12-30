import { describe, it, expect } from "vitest";
import { buildCatalog } from "./catalog";
import { buildContentIndex, type ContentSources } from "./contentIndex";
import { toIaFile } from "./iaFile";
import { NO_THUMBNAIL } from "./thumbnails";
import type { ImageCollection } from "./types/ImageMetadata";
import type { Make, Product } from "./schemas/records";
import type { ProductType } from "./schemas/taxonomy";

const withThumbnail: ImageCollection = {
  webp: [
    {
      format: "webp",
      width: 110,
      height: 150,
      url: "/img/ia/x.webp",
      sourceType: "image/webp",
      srcset: "",
      filename: "",
      outputPath: "",
      size: 1,
    },
  ],
  jpeg: [],
};

const productTypes: ProductType[] = [
  { slug: "film-cameras", label: "Film cameras" },
  { slug: "lenses", label: "Lenses" },
];
const make = (id: string, name: string, aliases: string[] = []): Make => ({ id, name, aliases, body: "" });
const product = (id: string, model: string, extra: Partial<Product> = {}): Product => ({
  id, model, productType: "film-cameras", make: id.split("/")[0], aliases: [], relatedLinks: [],
  troubleshooting: [], body: "", ...extra,
});

const records = {
  makes: { nikon: make("nikon", "Nikon", ["Nikkormat"]), contax: make("contax", "Contax") },
  products: {
    "nikon/f2": product("nikon/f2", "F2", { relatedLinks: ["f2-video"] }),
    "nikon/md-3": product("nikon/md-3", "MD-3", { aliases: ["MD3"] }),
    "contax/139": product("contax/139", "139"),
    "contax/35": product("contax/35", "35"),
    "nikon/nikkor-50mm": product("nikon/nikkor-50mm", "Nikkor 50mm", { productType: "lenses" }),
  },
};

const sources = (overrides: Partial<ContentSources> = {}): ContentSources => ({
  catalog: buildCatalog(records, productTypes, [
    { id: "md-3-manual", products: ["nikon/md-3"], related: ["nikon/f2"], docType: "repair-manual", entry: { identifier: "repaircameras-md-3-manual", file: "md-3-manual.pdf", title: "MD-3" } },
  ]),
  productTypes,
  specs: { styles: [], film: [], mounts: [] },
  ia: {},
  links: {},
  publications: {},
  ...overrides,
});

describe("buildContentIndex", () => {
  it("lists the product types for choosing one", () => {
    expect(buildContentIndex(sources()).productTypes).toEqual([
      { slug: "film-cameras", label: "Film cameras" },
      { slug: "lenses", label: "Lenses" },
    ]);
  });

  it("lists the styles, film and mounts a product can have, without what only the site shows", () => {
    const styles = [{ slug: "slr", label: "SLR", title: "Single-lens reflex cameras", description: "A mirror" }];
    const specs = {
      styles: [{ productType: "film-cameras", styles }],
      film: [{ slug: "120", label: "120", productTypes: ["film-cameras"] }],
      mounts: [{ slug: "m42", label: "M42" }, { slug: "canon-ef", label: "Canon EF", note: "EF-S too" }],
    };
    expect(buildContentIndex(sources({ specs })).specs).toEqual({
      ...specs,
      styles: [{ productType: "film-cameras", styles: [{ slug: "slr", label: "SLR" }] }],
    });
  });

  it("indexes makes by name with their aliases", () => {
    expect(buildContentIndex(sources()).makes).toEqual([
      { id: "contax", name: "Contax", aliases: [] },
      { id: "nikon", name: "Nikon", aliases: ["Nikkormat"] },
    ]);
  });

  it("indexes products with their make, type, links and the documents listing them", () => {
    const index = buildContentIndex(sources());
    expect(index.products.find((p) => p.id === "nikon/f2")).toEqual({
      id: "nikon/f2",
      make: "nikon",
      makeName: "Nikon",
      model: "F2",
      productType: "film-cameras",
      aliases: [],
      relatedLinks: ["f2-video"],
      documents: [],
      related: ["md-3-manual"],
    });
  });

  it("sorts products by make, then model in natural order", () => {
    expect(buildContentIndex(sources()).products.map((p) => p.id)).toEqual([
      "contax/35", "contax/139", "nikon/f2", "nikon/md-3", "nikon/nikkor-50mm",
    ]);
  });

  it("indexes files with their item, publication details, thumbnail and products", () => {
    const index = buildContentIndex(sources({
      ia: {
        issue: toIaFile(
          "issue",
          {
            identifier: "repaircameras-issue",
            file: "issue.pdf",
            title: "SPT Journal 1972, May-June",
            publication: "spt-journal",
            date: "1972-05",
            issue: "May-June",
          },
          withThumbnail,
        ),
        manual: {
          ...toIaFile(
            "manual",
            { identifier: "repaircameras-manual", file: "manual.pdf", title: "Nikon MD-3 Manual", description: "Service manual" },
            NO_THUMBNAIL,
          ),
          products: ["nikon/md-3"],
          related: ["nikon/f2"],
        },
      },
    }));

    expect(index.files).toEqual([
      {
        id: "manual",
        identifier: "repaircameras-manual",
        file: "manual.pdf",
        title: "Nikon MD-3 Manual",
        description: "Service manual",
        hasThumbnail: false,
        products: ["nikon/md-3"],
        related: ["nikon/f2"],
      },
      {
        id: "issue",
        identifier: "repaircameras-issue",
        file: "issue.pdf",
        title: "SPT Journal 1972, May-June",
        publication: "spt-journal",
        date: "1972-05",
        issue: "May-June",
        hasThumbnail: true,
        products: [],
        related: [],
      },
    ]);
  });

  it("marks the files the Library lists", () => {
    const ia = {
      bellows: toIaFile("bellows", { identifier: "repaircameras-bellows", file: "bellows.pdf",
        title: "Replacement Bellows" }, NO_THUMBNAIL),
    };
    const listed = buildContentIndex(sources({ ia, library: { documents: ["bellows"] } }));
    expect(listed.files[0]).toMatchObject({ id: "bellows", library: true });
    expect(buildContentIndex(sources({ ia })).files[0]).not.toHaveProperty("library");
  });

  it("indexes links and publications by id and title", () => {
    const index = buildContentIndex(sources({
      links: {
        "pentax-k1000-youtube": {
          title: "Pentax K1000 repair",
          url: "https://youtube.com/watch?v=x",
          description: "",
          thumbnail: NO_THUMBNAIL,
        },
      },
      publications: {
        "spt-journal": { id: "spt-journal", title: "SPT Journal", description: "", url: "/publications/spt-journal/" },
      },
    }));

    expect(index.links).toEqual([
      { id: "pentax-k1000-youtube", title: "Pentax K1000 repair", url: "https://youtube.com/watch?v=x" },
    ]);
    expect(index.publications).toEqual([{ id: "spt-journal", title: "SPT Journal" }]);
  });
});
