import { isBeta } from "../lib/build/siteEnv.ts";
import { buildContentIndex } from "../lib/contentIndex.ts";

// A summary of all site content for the admin to search (see lib/contentIndex.ts)
export const data = {
  eleventyExcludeFromCollections: true,
  // The beta has no admin to search it
  permalink: isBeta() ? false : "/admin/content-index.json",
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
