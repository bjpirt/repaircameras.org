import { buildContentIndex } from "../lib/contentIndex.ts";

// A summary of all site content for the admin to search (see lib/contentIndex.ts)
export const data = {
  eleventyExcludeFromCollections: true,
  permalink: "/admin/content-index.json",
};

export function render({ catalog, taxonomy, ia, links, publications, library }) {
  const index = buildContentIndex({
    catalog,
    productTypes: taxonomy["product-types"],
    specs: taxonomy,
    ia,
    links,
    publications,
    library,
  });
  return JSON.stringify(index);
}
