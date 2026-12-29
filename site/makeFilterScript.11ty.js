import { bundle } from "../lib/build/bundle.ts";
import { MAKE_FILTER_SCRIPT_URL } from "../lib/makeFilter/makeFilter.ts";

// The filter on the pages of makes with many products
export const data = {
  eleventyExcludeFromCollections: true,
  permalink: MAKE_FILTER_SCRIPT_URL,
};

export const render = () => bundle("lib/makeFilter/main.ts");
