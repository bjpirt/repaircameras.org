import { bundle } from "../lib/build/bundle.ts";
import { LIST_FILTER_SCRIPT_URL } from "../lib/listFilter/listFilter.ts";

// The filters on the style and mount pages
export const data = {
  eleventyExcludeFromCollections: true,
  permalink: LIST_FILTER_SCRIPT_URL,
};

export const render = () => bundle("lib/listFilter/main.ts");
