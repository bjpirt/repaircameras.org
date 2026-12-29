import { item } from "../_layouts/item.11ty.tsx";
import { renderMarkdown } from "../lib/markdown.ts";
import { specLines } from "../lib/browse.ts";
import { makeTypeUrl, typeUrl, type ProductPage } from "../lib/catalog.ts";

// A product's page: its description, the documents that cover it, those related
// to it, and its links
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
    manufacturer: productPage.make.name,
    model: product.model,
    aliases: product.aliases,
    specs: specLines(productPage, data.catalog.browse, data.taxonomy),
    troubleshooting: product.troubleshooting,
    relatedLinks: product.relatedLinks,
    relatedArchives: productPage.documents,
    relatedDocuments: productPage.related,
  });
}
