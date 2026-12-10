import { describe, expect, it } from "vitest";
import {
  descriptorId,
  migrate,
  nameKey,
  parseCamerasCovered,
  type LibraryRow,
  type MigrationInputs,
  type SourcePage,
} from "./migrate";
import { renderReport } from "./report";

const page = (
  section: SourcePage["section"],
  make: string,
  slug: string,
  fields: Partial<SourcePage["page"]> = {},
): SourcePage => ({
  section,
  make,
  slug,
  page: {
    manufacturer: make[0].toUpperCase() + make.slice(1),
    model: slug.toUpperCase(),
    body: "",
    relatedLinks: [],
    relatedArchives: [],
    aliases: [],
    troubleshooting: [],
    otherFrontmatter: { layout: "item.11ty.tsx", tags: ["cameras"] },
    ...fields,
  },
});

const row = (fields: Partial<LibraryRow>): LibraryRow => ({
  FileID: "f",
  State: "guessed",
  ProductType: "",
  Manufacturer: "",
  Model: "",
  CamerasCovered: "",
  ArchiveId: "",
  Title: "",
  DocType: "service-manual",
  Series: "",
  ...fields,
});

const inputs = (overrides: Partial<MigrationInputs> = {}): MigrationInputs => ({
  pages: [],
  makeIndexes: [],
  taxonomy: {
    "product-types": [
      { slug: "film-cameras", label: "Film cameras", section: "cameras" },
      { slug: "lenses", label: "Lenses", section: "lenses" },
      { slug: "shutters", label: "Shutters", section: "cameras" },
      { slug: "camera-accessories", label: "Accessories", section: "cameras", legacySlugs: ["accessories"] },
    ],
    makes: [],
    series: [],
  } as unknown as MigrationInputs["taxonomy"],
  publications: {},
  rows: [],
  descriptors: [],
  redirects: [],
  ...overrides,
});

describe("helpers", () => {
  it("folds names for matching", () => {
    expect(nameKey("Voigtländer")).toBe("voigtlander");
    expect(nameKey("AE-1 Program")).toBe("ae1program");
  });

  it("parses CamerasCovered pairs", () => {
    expect(parseCamerasCovered("(Nikon, F2), (Canon, AE-1)")).toEqual([
      ["Nikon", "F2"],
      ["Canon", "AE-1"],
    ]);
    expect(parseCamerasCovered("")).toEqual([]);
  });

  it("strips the IA prefix from an identifier", () => {
    expect(descriptorId("repaircameras-nikon-f2-service-manual")).toBe("nikon-f2-service-manual");
    expect(descriptorId("someone-elses-item")).toBe("someone-elses-item");
  });
});

describe("migrate", () => {
  it("makes one make record per make, with aliases from makes.json", () => {
    const result = migrate(
      inputs({
        pages: [page("cameras", "fuji", "gw690"), page("lenses", "fuji", "ebc-50mm")],
        makeIndexes: [
          { section: "cameras", make: "fuji", name: "Fuji" },
          { section: "lenses", make: "fuji", name: "Fuji" },
        ],
        taxonomy: {
          ...inputs().taxonomy,
          makes: [
            { name: "Fuji", aliases: ["Fujica"] },
            { name: "Rollei", aliases: ["Rolleiflex"] },
          ],
        },
      }),
    );
    expect(result.makes).toEqual({ fuji: { record: { name: "Fuji", aliases: ["Fujica"] }, body: "" } });
    expect(result.report.makesWithoutPages).toEqual([{ name: "Rollei", aliases: ["Rolleiflex"] }]);
  });

  it("gives a product the type most of its documents name", () => {
    const result = migrate(
      inputs({
        pages: [page("cameras", "copal", "no-0", { model: "No. 0" })],
        rows: [
          row({ FileID: "a", Manufacturer: "Copal", Model: "No 0", ProductType: "shutters" }),
          row({ FileID: "b", Manufacturer: "Copal", Model: "No. 0", ProductType: "shutters" }),
          row({ FileID: "c", Manufacturer: "Copal", Model: "no-0", ProductType: "film-cameras" }),
        ],
      }),
    );
    expect(result.products["copal/no-0"].record.productType).toBe("shutters");
    expect(result.report.typeConflicts).toEqual([
      { product: "copal/no-0", productType: "shutters", votes: { shutters: 2, "film-cameras": 1 } },
    ]);
  });

  it("maps legacy types, breaks ties towards the section and defaults without votes", () => {
    const result = migrate(
      inputs({
        pages: [page("cameras", "nikon", "dp-1"), page("cameras", "nikon", "f2"), page("lenses", "nikon", "50mm")],
        rows: [
          row({ FileID: "a", Manufacturer: "Nikon", Model: "DP-1", ProductType: "accessories" }),
          row({ FileID: "b", Manufacturer: "Nikon", Model: "F2", ProductType: "shutters" }),
          row({ FileID: "c", Manufacturer: "Nikon", Model: "F2", ProductType: "film-cameras" }),
          row({ FileID: "d", Manufacturer: "Nikon", Model: "F2", ProductType: "error", State: "error" }),
        ],
      }),
    );
    expect(result.products["nikon/dp-1"].record.productType).toBe("camera-accessories");
    expect(result.products["nikon/f2"].record.productType).toBe("film-cameras");
    expect(result.products["nikon/50mm"].record.productType).toBe("lenses");
    expect(result.report.typeDefaulted).toEqual([{ product: "nikon/50mm", productType: "lenses" }]);
  });

  it("lets set-aside rows never vote and reviewed rows outvote guessed ones", () => {
    const result = migrate(
      inputs({
        pages: [page("cameras", "copal", "sve"), page("cameras", "nikon", "fm")],
        rows: [
          row({ FileID: "a", Manufacturer: "Copal", Model: "SVE", ProductType: "shutters", State: "processed" }),
          row({ FileID: "b", Manufacturer: "Copal", Model: "SVE", ProductType: "film-cameras", State: "duplicate" }),
          row({ FileID: "c", Manufacturer: "Copal", Model: "SVE", ProductType: "film-cameras", State: "new" }),
          row({ FileID: "d", Manufacturer: "Nikon", Model: "FM", ProductType: "lenses", State: "new" }),
        ],
      }),
    );
    expect(result.products["copal/sve"].record.productType).toBe("shutters");
    expect(result.products["nikon/fm"].record.productType).toBe("lenses");
    expect(result.report.typeConflicts).toEqual([]);
  });

  it("lets a page set its own product type, and reports one that doesn't exist", () => {
    const fm = (productType: string) => ({ otherFrontmatter: { layout: "item.11ty.tsx", productType } });
    const result = migrate(
      inputs({
        pages: [page("cameras", "kodak", "kodamatic", fm("shutters")), page("cameras", "kodak", "brownie", fm("boxes"))],
        rows: [row({ Manufacturer: "Kodak", Model: "Kodamatic", ProductType: "film-cameras", State: "processed" })],
      }),
    );
    expect(result.products["kodak/kodamatic"].record.productType).toBe("shutters");
    expect(result.products["kodak/brownie"].record.productType).toBe("film-cameras");
    expect(result.report.typeUnknown).toEqual([{ product: "kodak/brownie", productType: "boxes" }]);
    expect(result.report.typeDefaulted).toEqual([]);
    expect(result.report.droppedFrontmatter).toEqual([]);
  });

  it("keeps a page's content and reports what it drops", () => {
    const result = migrate(
      inputs({
        pages: [
          page("cameras", "pentax", "mx", {
            model: "MX",
            body: "Notes",
            aliases: ["Asahi Pentax MX"],
            relatedLinks: ["pentax-mx-youtube"],
            troubleshooting: [{ symptom: "s", cause: "c", solution: "x" }],
            otherFrontmatter: { layout: "item.11ty.tsx", tags: ["cameras"], legacy: true },
          }),
        ],
      }),
    );
    expect(result.products["pentax/mx"]).toEqual({
      record: {
        model: "MX",
        productType: "film-cameras",
        aliases: ["Asahi Pentax MX"],
        relatedLinks: ["pentax-mx-youtube"],
        troubleshooting: [{ symptom: "s", cause: "c", solution: "x" }],
      },
      body: "Notes",
    });
    expect(result.report.droppedFrontmatter).toEqual([{ product: "pentax/mx", fields: ["legacy"] }]);
  });

  it("reports a name two products claim and a page naming its make differently", () => {
    const result = migrate(
      inputs({
        pages: [
          page("cameras", "canon", "canonet-ql", { manufacturer: "Canon" }),
          page("cameras", "canon", "canonet-28", { manufacturer: "Canon", aliases: ["Canonet QL"] }),
          page("cameras", "voigtlander", "bessamatic", { manufacturer: "Voigtlander" }),
        ],
        makeIndexes: [{ section: "cameras", make: "voigtlander", name: "Voigtländer" }],
      }),
    );
    expect(result.report.ambiguousNames).toEqual([
      { make: "canon", name: "canonetql", products: ["canon/canonet-28", "canon/canonet-ql"] },
    ]);
    expect(result.report.pageMakeNames).toEqual([
      { product: "voigtlander/bessamatic", pageManufacturer: "Voigtlander", makeName: "Voigtländer" },
    ]);
  });

  it("works out Products from the headline, the pages listing it and CamerasCovered", () => {
    const result = migrate(
      inputs({
        pages: [
          page("cameras", "nikon", "f2"),
          page("cameras", "nikon", "f3", { relatedArchives: ["nikon-f2-service-manual"] }),
          page("cameras", "nikon", "fm"),
        ],
        rows: [
          row({
            FileID: "a",
            State: "processed",
            Manufacturer: "Nikon",
            Model: "F2",
            CamerasCovered: "(Nikon, FM), (Nikon, Unknown)",
            ArchiveId: "repaircameras-nikon-f2-service-manual",
            Title: "Nikon F2 Service Manual",
          }),
        ],
        descriptors: ["nikon-f2-service-manual", "orphan"],
      }),
    );
    expect(result.documentProducts).toEqual({ a: ["nikon/f2", "nikon/f3", "nikon/fm"] });
    expect(result.report.productsMismatch).toEqual([
      {
        fileId: "a",
        title: "Nikon F2 Service Manual",
        identifier: "repaircameras-nikon-f2-service-manual",
        pagesOnly: ["nikon/f3"],
        libraryOnly: ["nikon/f2", "nikon/fm"],
      },
    ]);
    expect(result.report.unresolvedCovered).toEqual([
      { manufacturer: "Nikon", model: "Unknown", rows: 1, published: 1 },
    ]);
    expect(result.report.descriptorsWithoutRow).toEqual(["orphan"]);
  });

  it("makes a product for a published headline with no page, without a redirect", () => {
    const published = { State: "processed", ProductType: "camera-accessories" };
    const result = migrate(
      inputs({
        pages: [page("cameras", "nikon", "f2"), page("cameras", "nikon", "gro")],
        makeIndexes: [{ section: "cameras", make: "nikon", name: "Nikon" }],
        rows: [
          row({ FileID: "a", ...published, Manufacturer: "Nikon", Model: "MD-2", CamerasCovered: "(Nikon, F2)", ArchiveId: "repaircameras-a" }),
          row({ FileID: "b", ...published, Manufacturer: "Nikon", Model: "MD 2", ArchiveId: "repaircameras-b" }),
          row({ FileID: "c", ...published, Manufacturer: "Nikon", Model: "Groß", ArchiveId: "repaircameras-c" }),
          row({ FileID: "d", ...published, Manufacturer: "Nikon", Model: "MD-4", ArchiveId: "" }),
          row({ FileID: "e", ...published, Manufacturer: "Nikon", Model: "Various", ArchiveId: "repaircameras-e" }),
        ],
      }),
    );
    expect(result.products["nikon/md-2"]).toEqual({
      record: { model: "MD-2", productType: "camera-accessories", aliases: [], relatedLinks: [], troubleshooting: [] },
      body: "",
    });
    expect(result.products["nikon/md-4"]).toBeUndefined();
    expect(result.documentProducts).toMatchObject({ a: ["nikon/md-2", "nikon/f2"], b: ["nikon/md-2"] });
    expect(result.report.libraryProducts).toEqual([{ product: "nikon/md-2", model: "MD-2", fileId: "a" }]);
    expect(result.report.libraryProductClashes).toEqual([{ fileId: "c", model: "Groß", product: "nikon/gro" }]);
    expect(result.redirects.map((r) => r.from)).not.toContain("/cameras/nikon/md-2/");
  });

  it("reports names that match nothing, but not Various or set-aside rows", () => {
    const result = migrate(
      inputs({
        pages: [page("cameras", "kodak", "retina-ii")],
        rows: [
          row({ FileID: "a", Manufacturer: "Kodak", Model: "Retina" }),
          row({ FileID: "b", Manufacturer: "Kodak", Model: "Various" }),
          row({ FileID: "c", Manufacturer: "Kodak", Model: "Retina", State: "duplicate" }),
        ],
      }),
    );
    expect(result.report.unresolvedHeadlines).toEqual([
      { manufacturer: "Kodak", model: "Retina", rows: 1, published: 0 },
    ]);
  });

  it("counts whole issues apart from other published documents with no products", () => {
    const result = migrate(
      inputs({
        rows: [
          row({ FileID: "a", State: "processed", ArchiveId: "repaircameras-a", DocType: "issue", Series: "spt-journal" }),
          row({ FileID: "b", State: "processed", ArchiveId: "repaircameras-b", Title: "Bronica Various", Model: "Various" }),
        ],
        descriptors: ["a"],
      }),
    );
    expect(result.report.issuesWithoutProducts).toBe(1);
    expect(result.report.publishedWithoutProducts).toEqual([
      { fileId: "b", title: "Bronica Various", identifier: "repaircameras-b" },
    ]);
    expect(result.report.publishedWithoutDescriptor).toEqual([
      { fileId: "b", title: "Bronica Various", identifier: "repaircameras-b" },
    ]);
  });

  it("makes series records from series.json and the publications", () => {
    const journal = {
      slug: "spt-journal",
      title: "SPT Journal",
      kind: "periodical",
      hint: "h",
      docTypes: ["issue", "article"],
      importer: { folder: "spt-journal", issueProse: "the SPT Journal", articleProse: "SPT Journal", articleTitleSuffix: "SPT Article" },
    };
    const result = migrate(
      inputs({
        taxonomy: { ...inputs().taxonomy, series: [journal] } as MigrationInputs["taxonomy"],
        publications: {
          "spt-journal": { title: "SPT Journal", description: "The journal", cover: "spt-1972-05" },
          other: { title: "Other", description: "d" },
        },
      }),
    );
    const { slug: _slug, ...fields } = journal;
    expect(result.series["spt-journal"]).toEqual({ record: { ...fields, cover: "spt-1972-05" }, body: "The journal" });
    expect(result.report.seriesNotes).toEqual(["other: a publication with no series in series.json"]);
  });

  it("redirects moved pages and indexes without chains", () => {
    const result = migrate(
      inputs({
        pages: [page("cameras", "copal", "no-0"), page("cameras", "nikon", "f2"), page("lenses", "nikon", "50mm")],
        makeIndexes: [
          { section: "cameras", make: "copal", name: "Copal" },
          { section: "cameras", make: "nikon", name: "Nikon" },
          { section: "lenses", make: "nikon", name: "Nikon" },
        ],
        rows: [row({ Manufacturer: "Copal", Model: "No-0", ProductType: "shutters" })],
        redirects: [{ from: "/cameras/copal/zero/", to: "/cameras/copal/no-0/" }],
      }),
    );
    expect(result.redirects).toEqual([
      { from: "/cameras/", to: "/film-cameras/" },
      { from: "/cameras/copal/", to: "/products/copal/" },
      { from: "/cameras/copal/no-0/", to: "/products/copal/no-0/" },
      { from: "/cameras/copal/zero/", to: "/products/copal/no-0/" },
      { from: "/cameras/nikon/", to: "/products/nikon/" },
      { from: "/cameras/nikon/f2/", to: "/products/nikon/f2/" },
      // A lens make's page stays as the type listing; its products move
      { from: "/lenses/nikon/50mm/", to: "/products/nikon/50mm/" },
    ]);
    expect(result.report.redirectClashes).toEqual([]);
  });

  it("lower-cases a page's slug for its id, redirecting from the file's own spelling", () => {
    const result = migrate(
      inputs({
        pages: [page("cameras", "yashica", "fr-iI", { model: "FR II", relatedArchives: ["yashica-fr-ii-exploded-diagram"] })],
        rows: [
          row({ FileID: "a", State: "processed", Manufacturer: "Yashica", Model: "FR II", ArchiveId: "repaircameras-yashica-fr-ii-exploded-diagram" }),
        ],
        descriptors: ["yashica-fr-ii-exploded-diagram"],
      }),
    );
    expect(Object.keys(result.products)).toEqual(["yashica/fr-ii"]);
    expect(result.documentProducts).toEqual({ a: ["yashica/fr-ii"] });
    expect(result.redirects).toContainEqual({ from: "/cameras/yashica/fr-iI/", to: "/products/yashica/fr-ii/" });
  });

  it("renders every report section", () => {
    const markdown = renderReport(migrate(inputs({ pages: [page("cameras", "nikon", "f2")] })));
    expect(markdown).toContain("# Product migration report");
    expect(markdown).toContain("| Product records | 1 |");
    expect(markdown).toContain("_None._");
  });
});
