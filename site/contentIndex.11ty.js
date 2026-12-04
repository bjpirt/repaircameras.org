import { buildContentIndex } from "../lib/contentIndex.ts";

// A summary of all site content for the admin to search (see lib/contentIndex.ts)
export const data = {
  eleventyExcludeFromCollections: true,
  permalink: "/admin/content-index.json",
};

export function render({ collections, ia, links, publications }) {
  const index = buildContentIndex({
    manufacturers: collections.manufacturers ?? [],
    items: [...(collections.cameras ?? []), ...(collections.lenses ?? [])],
    ia,
    links,
    publications,
  });
  return JSON.stringify(index);
}
