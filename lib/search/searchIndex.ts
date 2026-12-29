import type { Catalog } from "../catalog";
import type { Document } from "../documents";
import type { DocType, Taxonomy } from "../schemas/taxonomy";

// What the site's search reads, published with each build at SEARCH_INDEX_URL:
// every make, product and published document, with the vocabulary labels the
// filters show. Empty fields are left out to keep the download small.

export const SEARCH_URL = "/search/";
export const SEARCH_INDEX_URL = "/search/index.json";
export const SEARCH_SCRIPT_URL = "/static/js/search.js";

export type Labels = Record<string, string>;

export type SearchMake = { id: string; name: string; aliases?: string[] };

export type SearchProduct = {
  id: string;
  // Its make's position in makes
  make: number;
  model: string;
  aliases?: string[];
  type: string;
  styles?: string[];
  film?: string[];
  mounts?: string[];
  // A lens's shortest and longest, in mm
  focalLength?: [number, number];
  maxAperture?: number;
};

// A style is of one product type, and heads a search for it with its title
export type SearchStyle = { label: string; type: string; title: string; description: string };

export type SearchDocument = {
  id: string;
  title: string;
  type: string;
  author?: string;
  // The positions in products of those it covers
  products?: number[];
  thumbnail?: string;
};

export type SearchIndex = {
  types: Labels;
  styles: Record<string, SearchStyle>;
  film: Labels;
  mounts: Labels;
  docTypes: Labels;
  makes: SearchMake[];
  products: SearchProduct[];
  documents: SearchDocument[];
};

export type SearchSources = {
  catalog: Catalog;
  taxonomy: Pick<Taxonomy, "product-types" | "styles" | "film" | "mounts" | "doc-types">;
  documents: Document[];
  // A document's thumbnail address, by its id
  thumbnails: Record<string, string | undefined>;
};

const list = <T>(values: T[] | undefined): T[] | undefined => (values && values.length > 0 ? values : undefined);

// Labels by key in the vocabulary's order, of the values something has
const labels = <T = string>(entries: [string, T][], used: Set<string>): Record<string, T> =>
  Object.fromEntries(entries.filter(([key]) => used.has(key)));

export function buildSearchIndex({ catalog, taxonomy, documents, thumbnails }: SearchSources): SearchIndex {
  // A make with no products has nothing to find
  const makes = catalog.makes.filter((m) => m.types.length > 0).map((m) => m.make);
  const makeAt = new Map(makes.map((make, i) => [make.id, i]));
  const pages = Object.values(catalog.products);
  const productAt = new Map(pages.map((p, i) => [p.id, i]));

  const products = pages.map(({ id, make, product }): SearchProduct => ({
    id,
    make: makeAt.get(make.id)!,
    model: product.model,
    aliases: list(product.aliases),
    type: product.productType,
    styles: list(product.styles),
    film: list(product.film),
    mounts: list(product.mounts),
    focalLength: product.focalLength && [product.focalLength.min, product.focalLength.max],
    maxAperture: product.maxAperture,
  }));

  const used = (values: (p: SearchProduct) => string[] | undefined) =>
    new Set(products.flatMap((p) => values(p) ?? []));
  const docTypes = new Set(documents.map((d) => d.docType));

  return {
    types: labels(taxonomy["product-types"].map((t) => [t.slug, t.label]), used((p) => [p.type])),
    styles: labels(
      taxonomy.styles.flatMap(({ productType: type, styles }) =>
        styles.map(({ slug, ...style }): [string, SearchStyle] => [slug, { ...style, type }]),
      ),
      used((p) => p.styles),
    ),
    film: labels(taxonomy.film.map((f) => [f.slug, f.label]), used((p) => p.film)),
    mounts: labels(taxonomy.mounts.map((m) => [m.slug, m.label]), used((p) => p.mounts)),
    docTypes: labels(taxonomy["doc-types"].map((d: DocType) => [d.slug, d.display]), docTypes),
    makes: makes.map(({ id, name, aliases }) => ({ id, name, aliases: list(aliases) })),
    products,
    documents: documents.map((d) => ({
      id: d.id,
      title: d.entry.title,
      type: d.docType,
      author: d.entry.author,
      products: list(d.products.map((id) => productAt.get(id)!)),
      thumbnail: thumbnails[d.id],
    })),
  };
}
