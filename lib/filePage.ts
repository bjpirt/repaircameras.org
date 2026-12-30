import { makeTypeUrl, typeUrl, type Catalog, type ProductPage } from "./catalog";
import type { Library } from "./library";
import { groupDocuments } from "./productPage";
import type IaFile from "./types/IaFile";
import type Publication from "./types/Publication";

// What a document's page (/files/{id}/) shows around the document: where it
// sits in the site, and other documents for the same product

// How many other documents it shows, in one row
export const MORE = 6;

type Crumb = { title: string; url: string };

// The product naming the document: the first it covers
const headline = (file: IaFile, { products }: Pick<Catalog, "products">): ProductPage | undefined =>
  products[file.products?.[0] ?? ""];

// The way to it from the home page, as its URL doesn't say: through its
// product, its publication or the Library. A document in none has no trail
export function fileTrail(
  file: IaFile,
  catalog: Pick<Catalog, "products">,
  publications: Record<string, Publication>,
  library: Pick<Library, "documents" | "url">,
): Crumb[] | undefined {
  const publication = publications[file.publication ?? ""];
  if (publication) {
    return [{ title: "Publications", url: "/publications/" }, { title: publication.title, url: publication.url }];
  }
  const page = headline(file, catalog);
  if (page) {
    return [
      { title: page.type.label, url: typeUrl(page.type.slug) },
      { title: page.make.name, url: makeTypeUrl(page.type.slug, page.make.id) },
      { title: page.product.model, url: page.url },
    ];
  }
  return library.documents.includes(file.id) ? [{ title: "Library", url: library.url }] : undefined;
}

export type MoreDocuments = { page: ProductPage; files: IaFile[] };

// Other documents covering its headline product, the make's own first as on
// that product's page
export function moreDocuments(
  file: IaFile,
  catalog: Pick<Catalog, "products">,
  ia: Record<string, IaFile>,
): MoreDocuments | undefined {
  const page = headline(file, catalog);
  if (!page) return undefined;
  const { fromMake, independent } = groupDocuments(page.documents.filter((id) => id !== file.id), page.make, ia);
  const files = [...fromMake, ...independent].slice(0, MORE);
  return files.length > 0 ? { page, files } : undefined;
}
