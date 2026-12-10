// Phase 3's one-off migration, re-run until its reports are clean and then run
// once at cutover: turns the hand-written camera and lens pages into product and
// make records, series.json and the publication files into series records,
// works out each library document's Products, and maps every moved URL. Pure:
// bin/migrate-products.ts reads the inputs and writes the results.
import type { ItemPage } from "../types/itemPage";
import type { PublicationEntry } from "../schemas/publication";
import type { MakeRecord, ProductRecord, SeriesRecord } from "../schemas/records";
import type { Taxonomy } from "../schemas/taxonomy";
import type { Redirect } from "../redirects";
import { slugify } from "../slug";
import { MAKES_URL, makeTypeUrl, makeUrl, productUrl, typeUrl } from "../catalog";

export type OldSection = "cameras" | "lenses";

export type SourcePage = { section: OldSection; make: string; slug: string; page: ItemPage };
export type SourceMakeIndex = { section: OldSection; make: string; name: string };
export type LibraryRow = {
  FileID: string;
  State: string;
  ProductType: string;
  Manufacturer: string;
  Model: string;
  CamerasCovered: string;
  ArchiveId: string;
  Title: string;
  DocType: string;
  Series: string;
};

export type MigrationInputs = {
  pages: SourcePage[];
  makeIndexes: SourceMakeIndex[];
  taxonomy: Pick<Taxonomy, "product-types" | "makes" | "series">;
  publications: Record<string, PublicationEntry>;
  rows: LibraryRow[];
  // site/_data/ia ids that exist
  descriptors: string[];
  redirects: Redirect[];
};

export type WithBody<T> = { record: T; body: string };

export type MigrationReport = {
  typeDefaulted: { product: string; productType: string }[];
  typeConflicts: { product: string; productType: string; votes: Record<string, number> }[];
  // A page's productType that isn't in product-types.json
  typeUnknown: { product: string; productType: string }[];
  ambiguousNames: { make: string; name: string; products: string[] }[];
  pageMakeNames: { product: string; pageManufacturer: string; makeName: string }[];
  droppedFrontmatter: { product: string; fields: string[] }[];
  makesWithoutPages: { name: string; aliases: string[] }[];
  // Products made for published documents whose headline has no page
  libraryProducts: { product: string; model: string; fileId: string }[];
  // ...and those whose slug another product already has (no product made)
  libraryProductClashes: { fileId: string; model: string; product: string }[];
  unresolvedHeadlines: { manufacturer: string; model: string; rows: number; published: number }[];
  unresolvedCovered: { manufacturer: string; model: string; rows: number; published: number }[];
  productsMismatch: {
    fileId: string;
    title: string;
    identifier: string;
    pagesOnly: string[];
    libraryOnly: string[];
  }[];
  // Whole issues are listed on their series' page, so having no product is fine
  issuesWithoutProducts: number;
  publishedWithoutProducts: { fileId: string; title: string; identifier: string }[];
  publishedWithoutDescriptor: { fileId: string; title: string; identifier: string }[];
  descriptorsWithoutRow: string[];
  seriesNotes: string[];
  redirectClashes: string[];
};

export type MigrationResult = {
  makes: Record<string, WithBody<MakeRecord>>;
  products: Record<string, WithBody<ProductRecord>>;
  series: Record<string, WithBody<SeriesRecord>>;
  redirects: Redirect[];
  // FileID → product ids, headline first
  documentProducts: Record<string, string[]>;
  report: MigrationReport;
};

// The states whose rows are on the site
export const PUBLISHED_STATES = ["processed", "corrected"];
// Rows set aside: they don't vote on types and their names aren't reported.
// A withdrawn row is on the Archive but kept off the site.
const SET_ASIDE_STATES = ["duplicate", "error", "out-of-scope", "multifile", "withdrawn"];
// Rows someone has confirmed
const REVIEWED_STATES = ["ready", "uploaded", "archived", ...PUBLISHED_STATES];
const IA_PREFIX = "repaircameras-";
// The product type a page gets from its old section when no document says
const SECTION_DEFAULT_TYPE: Record<OldSection, string> = { cameras: "film-cameras", lenses: "lenses" };

// A name folded for matching: "Voigtländer" and "voigtlander", "AE-1" and "AE1"
export const nameKey = (name: string): string =>
  name
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .toLowerCase()
    .replace(/ß/g, "ss")
    .replace(/[^a-z0-9]/g, "");

// "(Nikon, F2), (Canon, AE-1)" → [["Nikon", "F2"], ["Canon", "AE-1"]]
export const parseCamerasCovered = (value: string): [string, string][] =>
  [...(value ?? "").matchAll(/\(([^)]*)\)/g)]
    .map((match): [string, string] => {
      const [make = "", model = ""] = match[1].split(",").map((bit) => bit.trim());
      return [make, model];
    })
    .filter(([make, model]) => make || model);

// The file page id of a document on the Internet Archive (Q10)
export const descriptorId = (archiveId: string): string =>
  archiveId.startsWith(IA_PREFIX) ? archiveId.slice(IA_PREFIX.length) : archiveId;

const unique = <T>(items: T[]): T[] => [...new Set(items)];
const byKey = <T>(key: (item: T) => string) => (a: T, b: T) => key(a).localeCompare(key(b));
const count = <T>(items: T[], key: (item: T) => string) => {
  const groups = new Map<string, T[]>();
  for (const item of items) groups.set(key(item), [...(groups.get(key(item)) ?? []), item]);
  return groups;
};

export function migrate(inputs: MigrationInputs): MigrationResult {
  const report: MigrationReport = {
    typeDefaulted: [],
    typeConflicts: [],
    typeUnknown: [],
    ambiguousNames: [],
    pageMakeNames: [],
    droppedFrontmatter: [],
    makesWithoutPages: [],
    libraryProducts: [],
    libraryProductClashes: [],
    unresolvedHeadlines: [],
    unresolvedCovered: [],
    productsMismatch: [],
    issuesWithoutProducts: 0,
    publishedWithoutProducts: [],
    publishedWithoutDescriptor: [],
    descriptorsWithoutRow: [],
    seriesNotes: [],
    redirectClashes: [],
  };

  // A product's id is its page's slug in lower case (yashica/fr-iI.md is
  // yashica/fr-ii); the old URL keeps the file's own spelling
  const pages = inputs.pages.map((p) => ({ ...p, slug: p.slug.toLowerCase(), fileSlug: p.slug }));

  // --- Makes ---------------------------------------------------------------
  // One record per make directory, across sections; aliases from makes.json
  const makeNames = new Map<string, string>();
  for (const index of [...inputs.makeIndexes].sort((a, b) => a.section.localeCompare(b.section))) {
    if (!makeNames.has(index.make)) makeNames.set(index.make, index.name);
  }
  for (const page of pages) {
    if (!makeNames.has(page.make)) makeNames.set(page.make, page.page.manufacturer);
  }

  const makeOfKey = new Map<string, string>();
  const makes: MigrationResult["makes"] = {};
  for (const [make, name] of [...makeNames].sort(([a], [b]) => a.localeCompare(b))) {
    const entry = inputs.taxonomy.makes.find((m) => nameKey(m.name) === nameKey(name));
    makes[make] = { record: { name, aliases: entry?.aliases ?? [] }, body: "" };
    for (const known of [make, name, ...(entry?.aliases ?? [])]) makeOfKey.set(nameKey(known), make);
  }
  for (const entry of inputs.taxonomy.makes) {
    if (!makeOfKey.has(nameKey(entry.name))) {
      report.makesWithoutPages.push({ name: entry.name, aliases: entry.aliases ?? [] });
    }
  }

  // --- Products: names ------------------------------------------------------
  const productOfKey = new Map<string, string>();
  const claimed = new Map<string, Set<string>>();
  for (const { make, slug, page } of pages) {
    const id = `${make}/${slug}`;
    for (const name of unique([page.model, ...page.aliases, slug].map(nameKey))) {
      const key = `${make}|${name}`;
      claimed.set(key, new Set([...(claimed.get(key) ?? []), id]));
      if (!productOfKey.has(key)) productOfKey.set(key, id);
    }
  }
  for (const [key, ids] of claimed) {
    if (ids.size > 1) {
      const [make, name] = key.split("|");
      report.ambiguousNames.push({ make, name, products: [...ids].sort() });
    }
  }

  const resolve = (manufacturer: string, model: string): string | undefined => {
    const make = makeOfKey.get(nameKey(manufacturer ?? ""));
    const name = nameKey(model ?? "");
    if (!make || !name || name === "various") return undefined;
    return productOfKey.get(`${make}|${name}`);
  };

  // A published document whose headline names no page gets a product of its
  // own, as linking it makes a page today (an accessory, say, whose bodies are
  // in CamerasCovered)
  const isPublished = (row: LibraryRow) => PUBLISHED_STATES.includes(row.State) && !!row.ArchiveId;
  const libraryPages: (SourcePage & { fileId: string; fileSlug: string })[] = [];
  for (const row of [...inputs.rows].sort(byKey((r) => r.FileID))) {
    if (!isPublished(row) || resolve(row.Manufacturer, row.Model)) continue;
    const make = makeOfKey.get(nameKey(row.Manufacturer ?? ""));
    const slug = slugify(row.Model ?? "");
    if (!make || !slug || nameKey(row.Model) === "various") continue;
    const id = `${make}/${slug}`;
    if (productOfKey.get(`${make}|${nameKey(slug)}`)) {
      report.libraryProductClashes.push({ fileId: row.FileID, model: row.Model, product: id });
      continue;
    }
    for (const name of unique([row.Model, slug].map(nameKey))) productOfKey.set(`${make}|${name}`, id);
    libraryPages.push({
      section: "cameras",
      make,
      slug,
      fileSlug: slug,
      fileId: row.FileID,
      page: {
        manufacturer: makes[make].record.name,
        model: row.Model,
        body: "",
        relatedLinks: [],
        relatedArchives: [],
        aliases: [],
        troubleshooting: [],
        otherFrontmatter: {},
      },
    });
  }
  report.libraryProducts = libraryPages.map((p) => ({ product: `${p.make}/${p.slug}`, model: p.page.model, fileId: p.fileId }));

  // --- Products: types ------------------------------------------------------
  const knownTypes = new Set(inputs.taxonomy["product-types"].map((p) => p.slug));
  const legacyTypes = new Map(
    inputs.taxonomy["product-types"].flatMap((p) => (p.legacySlugs ?? []).map((old) => [old, p.slug])),
  );
  // Reviewed rows vote first; rows only guessed so far count when no reviewed
  // row names the product. Set-aside rows (often stale copies) never vote.
  const reviewedVotes = new Map<string, Record<string, number>>();
  const guessedVotes = new Map<string, Record<string, number>>();
  for (const row of inputs.rows) {
    if (SET_ASIDE_STATES.includes(row.State)) continue;
    const id = resolve(row.Manufacturer, row.Model);
    const type = legacyTypes.get(row.ProductType) ?? row.ProductType;
    if (!id || !type) continue;
    const votes = REVIEWED_STATES.includes(row.State) ? reviewedVotes : guessedVotes;
    const tally = votes.get(id) ?? {};
    tally[type] = (tally[type] ?? 0) + 1;
    votes.set(id, tally);
  }
  const votesFor = (id: string) => reviewedVotes.get(id) ?? guessedVotes.get(id) ?? {};

  const products: MigrationResult["products"] = {};
  const oldUrl = new Map<string, string>();
  const madeFromLibrary = new Set(report.libraryProducts.map((p) => p.product));
  for (const { section, make, slug, fileSlug, page } of [...pages, ...libraryPages].sort(byKey((p) => `${p.make}/${p.slug}`))) {
    const id = `${make}/${slug}`;
    const tally = votesFor(id);
    const pageType = page.otherFrontmatter.productType;
    const eligible = Object.entries(tally)
      .filter(([type]) => knownTypes.has(type))
      .sort(([a, x], [b, y]) => y - x || Number(b === SECTION_DEFAULT_TYPE[section]) - Number(a === SECTION_DEFAULT_TYPE[section]) || a.localeCompare(b));
    // A type set on the page by hand wins: the only say a product without documents has
    const productType =
      typeof pageType === "string" && knownTypes.has(pageType)
        ? pageType
        : (eligible[0]?.[0] ?? SECTION_DEFAULT_TYPE[section]);
    if (pageType !== undefined && productType !== pageType) report.typeUnknown.push({ product: id, productType: String(pageType) });
    if (eligible.length === 0 && pageType === undefined) report.typeDefaulted.push({ product: id, productType });
    if (Object.keys(tally).length > 1 && pageType === undefined) report.typeConflicts.push({ product: id, productType, votes: tally });

    if (page.manufacturer !== makes[make].record.name) {
      report.pageMakeNames.push({ product: id, pageManufacturer: page.manufacturer, makeName: makes[make].record.name });
    }
    const dropped = Object.keys(page.otherFrontmatter).filter((field) => !["layout", "tags", "productType"].includes(field));
    if (dropped.length > 0) report.droppedFrontmatter.push({ product: id, fields: dropped });

    products[id] = {
      record: {
        model: page.model,
        productType,
        aliases: page.aliases,
        relatedLinks: page.relatedLinks,
        troubleshooting: page.troubleshooting,
      },
      body: page.body,
    };
    if (!madeFromLibrary.has(id)) oldUrl.set(id, `/${section}/${make}/${fileSlug}/`);
  }

  // --- Documents' Products (Q15) -------------------------------------------
  const pagesListing = new Map<string, string[]>();
  for (const { make, slug, page } of pages) {
    for (const file of page.relatedArchives) {
      pagesListing.set(file, [...(pagesListing.get(file) ?? []), `${make}/${slug}`]);
    }
  }
  const descriptors = new Set(inputs.descriptors);
  const describedRows = new Set<string>();
  const documentProducts: Record<string, string[]> = {};
  const unresolvedHeadlines: (LibraryRow & { published: boolean })[] = [];
  const unresolvedCovered: { manufacturer: string; model: string; published: boolean }[] = [];

  for (const row of [...inputs.rows].sort(byKey((r) => r.FileID))) {
    const published = isPublished(row);
    const fileId = published ? descriptorId(row.ArchiveId) : "";
    if (published) {
      if (descriptors.has(fileId)) describedRows.add(fileId);
      else report.publishedWithoutDescriptor.push({ fileId: row.FileID, title: row.Title, identifier: row.ArchiveId });
    }
    const fromPages = published ? (pagesListing.get(fileId) ?? []) : [];

    const headline = resolve(row.Manufacturer, row.Model);
    const namesHeadline = row.Manufacturer && row.Model && nameKey(row.Model) !== "various";
    const reportable = !SET_ASIDE_STATES.includes(row.State);
    if (!headline && namesHeadline && reportable) unresolvedHeadlines.push({ ...row, published });

    const covered: string[] = [];
    for (const [manufacturer, model] of parseCamerasCovered(row.CamerasCovered)) {
      const id = resolve(manufacturer, model);
      if (id) covered.push(id);
      else if (reportable) unresolvedCovered.push({ manufacturer, model, published });
    }

    const fromLibrary = unique([headline, ...covered].filter((id): id is string => !!id));
    const all = unique([...(headline ? [headline] : []), ...fromPages, ...covered]);
    if (all.length > 0) documentProducts[row.FileID] = all;

    if (published) {
      const pagesOnly = fromPages.filter((id) => !fromLibrary.includes(id));
      const libraryOnly = fromLibrary.filter((id) => !fromPages.includes(id));
      if (pagesOnly.length || libraryOnly.length) {
        report.productsMismatch.push({ fileId: row.FileID, title: row.Title, identifier: row.ArchiveId, pagesOnly, libraryOnly });
      }
      if (all.length === 0 && row.DocType === "issue" && row.Series) {
        report.issuesWithoutProducts += 1;
      } else if (all.length === 0) {
        report.publishedWithoutProducts.push({ fileId: row.FileID, title: row.Title, identifier: row.ArchiveId });
      }
    }
  }
  report.descriptorsWithoutRow = inputs.descriptors.filter((id) => !describedRows.has(id)).sort();

  const grouped = <T extends { published: boolean }>(items: T[], make: (t: T) => string, model: (t: T) => string) =>
    [...count(items, (t) => `${make(t)}\u0000${model(t)}`)]
      .map(([key, group]) => {
        const [manufacturer, modelName] = key.split("\u0000");
        return { manufacturer, model: modelName, rows: group.length, published: group.filter((t) => t.published).length };
      })
      .sort((a, b) => b.published - a.published || b.rows - a.rows || a.manufacturer.localeCompare(b.manufacturer));
  report.unresolvedHeadlines = grouped(unresolvedHeadlines, (r) => r.Manufacturer, (r) => r.Model);
  report.unresolvedCovered = grouped(unresolvedCovered, (c) => c.manufacturer, (c) => c.model);

  // --- Series ---------------------------------------------------------------
  const series: MigrationResult["series"] = {};
  for (const { slug, ...fields } of inputs.taxonomy.series) {
    const publication = inputs.publications[slug];
    if (publication && publication.title !== fields.title) {
      report.seriesNotes.push(`${slug}: series.json calls it "${fields.title}", its publication "${publication.title}"; kept "${fields.title}"`);
    }
    if (!publication?.description) report.seriesNotes.push(`${slug}: no description yet`);
    series[slug] = {
      record: { ...fields, ...(publication?.cover ? { cover: publication.cover } : {}) } as SeriesRecord,
      body: publication?.description ?? "",
    };
  }
  for (const id of Object.keys(inputs.publications)) {
    if (!series[id]) report.seriesNotes.push(`${id}: a publication with no series in series.json`);
  }

  // --- Redirects (Q7, Q8) ---------------------------------------------------
  const newUrl = productUrl;
  const newUrls = new Set<string>([MAKES_URL]);
  const typesOfMake = new Map<string, Set<string>>();
  for (const id of Object.keys(products)) {
    const make = id.split("/")[0];
    const type = products[id].record.productType;
    newUrls.add(newUrl(id)).add(typeUrl(type)).add(makeTypeUrl(type, make)).add(makeUrl(make));
    typesOfMake.set(make, new Set([...(typesOfMake.get(make) ?? []), type]));
  }

  const moved = new Map<string, string>();
  for (const [id, from] of oldUrl) if (from !== newUrl(id)) moved.set(from, newUrl(id));
  for (const { section, make } of inputs.makeIndexes) {
    const from = `/${section}/${make}/`;
    const to = section === "lenses" && typesOfMake.get(make)?.has("lenses") ? from : makeUrl(make);
    if (from !== to) moved.set(from, to);
  }
  if (!newUrls.has("/cameras/")) moved.set("/cameras/", typeUrl("film-cameras"));
  // Earlier redirects follow the pages they point to, so none chains
  for (const { from, to } of inputs.redirects) moved.set(from, moved.get(to) ?? to);

  const redirects = [...moved].map(([from, to]) => ({ from, to })).sort(byKey((r) => r.from));
  report.redirectClashes = redirects.filter((r) => newUrls.has(r.from)).map((r) => r.from);

  return { makes, products, series, redirects, documentProducts, report };
}
