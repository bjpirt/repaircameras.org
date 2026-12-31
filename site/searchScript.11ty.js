import { bundle } from "../lib/build/bundle.ts";
import { SEARCH_SCRIPT_URL } from "../lib/search/searchIndex.ts";

// The search script, which every page loads
export const data = {
  eleventyExcludeFromCollections: true,
  permalink: SEARCH_SCRIPT_URL,
};

export const render = () => bundle("lib/search/main.ts");
