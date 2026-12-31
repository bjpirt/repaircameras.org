import type { Catalog } from "./catalog";
import type { Library } from "./library";
import type { SpecChoice, SpecVocabularies } from "./productSpecs";
import type { ProductType } from "./schemas/taxonomy";
import type IaFile from "./types/IaFile";
import type Link from "./types/Link";
import type Publication from "./types/Publication";

// A summary of everything on the site, published with each build at
// /admin/content-index.json so the admin can search and pick content without
// reading hundreds of files from GitHub. It reflects the last deploy; records
// being edited are still fetched from GitHub so edits start from the latest.

export type IndexedMake = {
  id: string;
  name: string;
  aliases: string[];
};

export type IndexedProduct = {
  // "nikon/f2": its record's path under data/products/, and its page's URL
  id: string;
  make: string;
  makeName: string;
  model: string;
  productType: string;
  aliases: string[];
  relatedLinks: string[];
  // Ids of the published documents whose Products list it
  documents: string[];
  // Ids of the published documents whose RelatedProducts list it
  related: string[];
};

export type IndexedFile = {
  id: string;
  identifier: string;
  file: string;
  title: string;
  description?: string;
  publication?: string;
  date?: string;
  issue?: string;
  hasThumbnail: boolean;
  // The products it covers, headline first (the library's Products)
  products: string[];
  // The products it's useful for without covering them (RelatedProducts)
  related: string[];
  // About no product, so listed in the site's Library (lib/library.ts)
  library?: true;
};

export type IndexedLink = {
  id: string;
  title: string;
  url: string;
};

export type IndexedPublication = {
  id: string;
  title: string;
};

export type ContentIndex = {
  productTypes: Pick<ProductType, "slug" | "label">[];
  // The styles, film and mounts a product can be given
  specs: SpecVocabularies;
  makes: IndexedMake[];
  products: IndexedProduct[];
  files: IndexedFile[];
  links: IndexedLink[];
  publications: IndexedPublication[];
};

export type ContentSources = {
  catalog: Catalog;
  productTypes: ProductType[];
  specs: SpecVocabularies;
  ia: Record<string, IaFile>;
  links: Record<string, Link>;
  publications: Record<string, Publication>;
  // The Library's documents (lib/library.ts)
  library?: Pick<Library, "documents">;
};

const byName = (a: string, b: string) =>
  a.localeCompare(b, undefined, { numeric: true, sensitivity: "base" });

const choice = ({ slug, label, note }: SpecChoice): SpecChoice => ({ slug, label, ...(note ? { note } : {}) });

const indexFile = (file: IaFile, inLibrary: Set<string>): IndexedFile => ({
  id: file.id,
  identifier: file.identifier,
  file: file.file,
  title: file.title,
  ...(file.description ? { description: file.description } : {}),
  ...(file.publication ? { publication: file.publication } : {}),
  ...(file.date ? { date: file.date } : {}),
  ...(file.issue ? { issue: file.issue } : {}),
  hasThumbnail: file.thumbnail.webp.length > 0,
  products: file.products ?? [],
  related: file.related ?? [],
  ...(inLibrary.has(file.id) ? { library: true as const } : {}),
});

export function buildContentIndex({
  catalog,
  productTypes,
  specs,
  ia,
  links,
  publications,
  library,
}: ContentSources): ContentIndex {
  const products = Object.values(catalog.products);
  const inLibrary = new Set(library?.documents ?? []);

  return {
    productTypes: productTypes.map(({ slug, label }) => ({ slug, label })),
    specs: {
      styles: specs.styles.map(({ productType, styles }) => ({ productType, styles: styles.map(choice) })),
      film: specs.film.map((f) => ({ ...choice(f), productTypes: f.productTypes })),
      mounts: specs.mounts.map(choice),
    },
    makes: catalog.makes
      .map(({ make }) => ({ id: make.id, name: make.name, aliases: make.aliases }))
      .sort((a, b) => byName(a.name, b.name)),
    products: products
      .map((p) => ({
        id: p.id,
        make: p.make.id,
        makeName: p.make.name,
        model: p.product.model,
        productType: p.type.slug,
        aliases: p.product.aliases,
        relatedLinks: p.product.relatedLinks,
        documents: p.documents,
        related: p.related,
      }))
      .sort((a, b) => byName(a.makeName, b.makeName) || byName(a.model, b.model)),
    files: Object.values(ia)
      .map((file) => indexFile(file, inLibrary))
      .sort((a, b) => byName(a.title, b.title)),
    links: Object.entries(links)
      .map(([id, link]) => ({ id, title: link.title, url: link.url }))
      .sort((a, b) => byName(a.title, b.title)),
    publications: Object.values(publications)
      .map(({ id, title }) => ({ id, title }))
      .sort((a, b) => byName(a.title, b.title)),
  };
}
