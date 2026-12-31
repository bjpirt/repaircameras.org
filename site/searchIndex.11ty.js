import { readLibrary } from "../lib/build/library.ts";
import { publishedDocuments } from "../lib/documents.ts";
import { buildSearchIndex, SEARCH_INDEX_URL } from "../lib/search/searchIndex.ts";
import { thumbnailUrl } from "../lib/thumbnails.ts";

// What the search script reads (see lib/search/searchIndex.ts)
export const data = {
  eleventyExcludeFromCollections: true,
  permalink: SEARCH_INDEX_URL,
};

export function render({ catalog, taxonomy, ia }) {
  const thumbnails = Object.fromEntries(
    Object.values(ia)
      .filter((file) => file.thumbnail.webp.length > 0)
      .map((file) => [file.id, thumbnailUrl(file.thumbnail)]),
  );
  return JSON.stringify(buildSearchIndex({ catalog, taxonomy, documents: publishedDocuments(readLibrary()), thumbnails }));
}
