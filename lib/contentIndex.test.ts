import { describe, it, expect } from "vitest";
import { buildContentIndex, type ContentSources } from "./contentIndex";
import { toIaFile } from "./iaFile";
import { NO_THUMBNAIL } from "./thumbnails";
import type PageMetadata from "./types/PageMetadata";
import type { ImageCollection } from "./types/ImageMetadata";

const page = (url: string, data: PageMetadata["data"]): PageMetadata => ({
  page: { url },
  url,
  data,
});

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

const emptySources: ContentSources = {
  manufacturers: [],
  items: [],
  ia: {},
  links: {},
  publications: {},
};

describe("buildContentIndex", () => {
  it("indexes manufacturers by section, slug and name", () => {
    const index = buildContentIndex({
      ...emptySources,
      manufacturers: [
        page("/lenses/sigma/", { manufacturer: "Sigma" }),
        page("/cameras/pentax/", { manufacturer: "Pentax" }),
        page("/cameras/canon/", { manufacturer: "Canon" }),
      ],
    });

    expect(index.manufacturers).toEqual([
      { section: "cameras", slug: "canon", name: "Canon" },
      { section: "cameras", slug: "pentax", name: "Pentax" },
      { section: "lenses", slug: "sigma", name: "Sigma" },
    ]);
  });

  it("indexes cameras and lenses with their slugs, aliases and relations", () => {
    const index = buildContentIndex({
      ...emptySources,
      items: [
        page("/cameras/nikon/f55/", {
          manufacturer: "Nikon",
          model: "F55",
          aliases: ["N55"],
          relatedArchives: ["nikon-f55-service-manual"],
          relatedLinks: null,
        }),
        page("/lenses/canon/ef-24mm-f2-8/", { manufacturer: "Canon", model: "EF 24mm f/2.8" }),
      ],
    });

    expect(index.items).toEqual([
      {
        section: "lenses",
        manufacturerSlug: "canon",
        slug: "ef-24mm-f2-8",
        manufacturer: "Canon",
        model: "EF 24mm f/2.8",
        aliases: [],
        relatedArchives: [],
        relatedLinks: [],
      },
      {
        section: "cameras",
        manufacturerSlug: "nikon",
        slug: "f55",
        manufacturer: "Nikon",
        model: "F55",
        aliases: ["N55"],
        relatedArchives: ["nikon-f55-service-manual"],
        relatedLinks: [],
      },
    ]);
  });

  it("lists numeric models as text, in natural order", () => {
    const index = buildContentIndex({
      ...emptySources,
      items: [
        page("/cameras/contax/139/", { manufacturer: "Contax", model: 139 }),
        page("/cameras/contax/rts/", { manufacturer: "Contax", model: "RTS" }),
        page("/cameras/contax/35/", { manufacturer: "Contax", model: 35 }),
      ],
    });

    expect(index.items.map((item) => item.model)).toEqual(["35", "139", "RTS"]);
  });

  it("indexes files with their publication details and whether they have a thumbnail", () => {
    const index = buildContentIndex({
      ...emptySources,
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
        manual: toIaFile(
          "manual",
          { identifier: "repaircameras-manual", file: "manual.pdf", title: "Nikon F3 Manual", description: "Service manual" },
          NO_THUMBNAIL,
        ),
      },
    });

    expect(index.files).toEqual([
      { id: "manual", title: "Nikon F3 Manual", description: "Service manual", hasThumbnail: false },
      {
        id: "issue",
        title: "SPT Journal 1972, May-June",
        publication: "spt-journal",
        date: "1972-05",
        issue: "May-June",
        hasThumbnail: true,
      },
    ]);
  });

  it("indexes links and publications by id and title", () => {
    const index = buildContentIndex({
      ...emptySources,
      links: {
        "pentax-k1000-youtube": {
          title: "Pentax K1000 repair",
          url: "https://youtube.com/watch?v=x",
          description: "",
          thumbnail: NO_THUMBNAIL,
        },
      },
      publications: {
        "spt-journal": {
          id: "spt-journal",
          title: "SPT Journal",
          description: "",
          url: "/publications/spt-journal/",
        },
      },
    });

    expect(index.links).toEqual([
      { id: "pentax-k1000-youtube", title: "Pentax K1000 repair", url: "https://youtube.com/watch?v=x" },
    ]);
    expect(index.publications).toEqual([{ id: "spt-journal", title: "SPT Journal" }]);
  });

  it("rejects a page outside the cameras and lenses sections", () => {
    expect(() =>
      buildContentIndex({ ...emptySources, items: [page("/about/", { title: "About" })] }),
    ).toThrow("/about/ isn't in a known section (cameras, lenses)");
  });
});
