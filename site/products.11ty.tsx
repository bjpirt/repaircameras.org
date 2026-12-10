import { item } from "../_layouts/item.11ty.tsx";
import { renderMarkdown } from "../lib/markdown.ts";
import type { ProductPage } from "../lib/catalog.ts";

// A product's page: its description, the documents that list it and its links
export const data = {
  pagination: { data: "catalog.products", size: 1, alias: "productPage", addAllPagesToCollections: true, resolve: "values" },
  eleventyComputed: {
    permalink: ({ productPage }: { productPage: ProductPage }) => productPage.url,
    title: ({ productPage }: { productPage: ProductPage }) => productPage.title,
    breadcrumb: ({ productPage }: { productPage: ProductPage }) => productPage.product.model,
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
    troubleshooting: product.troubleshooting,
    relatedLinks: product.relatedLinks,
    relatedArchives: productPage.documents,
  });
}
