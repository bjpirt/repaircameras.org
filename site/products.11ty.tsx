import { item } from "../_layouts/item.11ty.tsx";
import { renderMarkdown } from "../lib/markdown.ts";
import { specLines } from "../lib/browse.ts";
import { goesWith, groupDocuments, similarProducts } from "../lib/productPage.ts";
import { relatedFilesFor } from "../lib/relatedFiles.ts";
import { makeTypeUrl, typeUrl, type ProductPage } from "../lib/catalog.ts";
import type { DocType } from "../lib/schemas/taxonomy.ts";

// A product's page: its description, the documents that cover it (its make's own,
// then the independent ones), those related to it, its links, and beside them
// the products it goes with and similar ones
export const data = {
  pagination: { data: "catalog.products", size: 1, alias: "productPage", addAllPagesToCollections: true, resolve: "values" },
  eleventyComputed: {
    permalink: ({ productPage }: { productPage: ProductPage }) => productPage.url,
    title: ({ productPage }: { productPage: ProductPage }) => productPage.title,
    breadcrumb: ({ productPage }: { productPage: ProductPage }) => productPage.product.model,
    // Its URL leaves out its type, so the trail says it: Home › Film cameras › Nikon › F2
    trail: ({ productPage }: { productPage: ProductPage }) => [
      { title: productPage.type.label, url: typeUrl(productPage.type.slug) },
      { title: productPage.make.name, url: makeTypeUrl(productPage.type.slug, productPage.make.id) },
    ],
  },
};

export function render(data: any) {
  const { productPage }: { productPage: ProductPage } = data;
  const { product } = productPage;
  return item({
    ...data,
    content: renderMarkdown(product.body),
    title: productPage.title,
    productPage,
    aliases: product.aliases,
    specs: specLines(productPage, data.catalog.browse, data.taxonomy),
    troubleshooting: product.troubleshooting,
    relatedLinks: product.relatedLinks,
    documents: groupDocuments(productPage.documents, productPage.make, data.ia),
    relatedDocuments: relatedFilesFor(productPage.related, data.ia),
    docTypes: Object.fromEntries(data.taxonomy["doc-types"].map((d: DocType) => [d.slug, d.display])),
    similar: similarProducts(productPage, data.catalog),
    goesWith: goesWith(productPage, data.catalog),
  });
}
