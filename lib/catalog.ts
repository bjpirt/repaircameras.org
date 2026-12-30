import type { Make, Product, Records } from "./schemas/records";
import type { Document } from "./documents";
import type { ProductType } from "./schemas/taxonomy";

// The pages generated from the make and product records:
//   /products/{make}/{model}/  a product, with the documents that cover it and
//                               those related to it. Its URL is its id, so
//                               reclassifying it never moves it
//   /products/{make}/           a make, with all its products grouped by type
//   /products/                  every make
//   /{type}/                    a product type's makes
//   /{type}/{make}/             a make's products of that type
// Pure: site/_data/catalog.js reads the records, taxonomy and library.

export type ProductPage = {
  id: string;
  product: Product;
  make: Make;
  type: ProductType;
  url: string;
  // "Nikon F2"
  title: string;
  // Ids of the published documents whose Products list it
  documents: string[];
  // Ids of the published documents whose RelatedProducts list it
  related: string[];
};

export type MakeTypePage = {
  make: Make;
  type: ProductType;
  url: string;
  title: string;
  products: ProductPage[];
};

export type TypePage = { type: ProductType; url: string; title: string; makes: MakeTypePage[] };

export type MakePage = { make: Make; url: string; title: string; types: MakeTypePage[] };

export type Catalog = {
  types: TypePage[];
  makeTypes: MakeTypePage[];
  makes: MakePage[];
  products: Record<string, ProductPage>;
  // Document id -> the ids of the products listing it, by title. Absent when
  // none do
  listedBy: Record<string, DocumentListing>;
};

// The products a document covers, and those it's related to
export type DocumentListing = { documents: string[]; related: string[] };

// Model names in natural order, so "35" sorts before "139"
const byModel = (a: ProductPage, b: ProductPage) =>
  a.product.model.localeCompare(b.product.model, undefined, { numeric: true });
const byTitle = (a: ProductPage, b: ProductPage) =>
  a.title.localeCompare(b.title, undefined, { numeric: true });
const byName = (a: { make: Make }, b: { make: Make }) => a.make.name.localeCompare(b.make.name);

export const MAKES_URL = "/products/";
export const productUrl = (id: string) => `${MAKES_URL}${id}/`;
export const makeUrl = (make: string) => `${MAKES_URL}${make}/`;
export const typeUrl = (type: string) => `/${type}/`;
export const makeTypeUrl = (type: string, make: string) => `/${type}/${make}/`;

export function buildCatalog(
  records: Pick<Records, "makes" | "products">,
  productTypes: ProductType[],
  documents: Document[],
): Catalog {
  const types = new Map(productTypes.map((t) => [t.slug, t]));

  // Product id -> the documents listing it, in one of the two lists
  const listings = (list: "products" | "related", what: string) => {
    const listedOn = new Map<string, string[]>();
    for (const doc of documents) {
      for (const id of doc[list]) {
        if (!records.products[id]) {
          throw new Error(`${doc.entry.identifier} lists ${what} ${id}, which has no record in data/products/`);
        }
        listedOn.set(id, [...(listedOn.get(id) ?? []), doc.id]);
      }
    }
    return listedOn;
  };
  const coveredBy = listings("products", "product");
  const relatedTo = listings("related", "related product");

  const products: Record<string, ProductPage> = {};
  for (const product of Object.values(records.products)) {
    const make = records.makes[product.make];
    const type = types.get(product.productType)!;
    products[product.id] = {
      id: product.id,
      product,
      make,
      type,
      url: productUrl(product.id),
      title: `${make.name} ${product.model}`,
      documents: coveredBy.get(product.id) ?? [],
      related: relatedTo.get(product.id) ?? [],
    };
  }

  const listedBy: Record<string, DocumentListing> = {};
  for (const page of Object.values(products).sort(byTitle)) {
    for (const list of ["documents", "related"] as const) {
      for (const id of page[list]) (listedBy[id] ??= { documents: [], related: [] })[list].push(page.id);
    }
  }

  const makeTypes: MakeTypePage[] = [];
  for (const type of productTypes) {
    for (const make of Object.values(records.makes)) {
      const ofType = Object.values(products)
        .filter((p) => p.type.slug === type.slug && p.make.id === make.id)
        .sort(byModel);
      if (ofType.length === 0) continue;
      makeTypes.push({ make, type, url: makeTypeUrl(type.slug, make.id), title: make.name, products: ofType });
    }
  }

  const typePages: TypePage[] = productTypes
    .map((type) => ({
      type,
      url: typeUrl(type.slug),
      title: type.label,
      makes: makeTypes.filter((m) => m.type.slug === type.slug).sort(byName),
    }))
    .filter((t) => t.makes.length > 0);

  const makes: MakePage[] = Object.values(records.makes)
    .map((make) => ({
      make,
      url: makeUrl(make.id),
      title: make.name,
      types: makeTypes.filter((m) => m.make.id === make.id),
    }))
    .sort(byName);

  return { types: typePages, makeTypes, makes, products, listedBy };
}
