import { isBeta } from "../lib/build/siteEnv.ts";
import { robotsTxt } from "../lib/robots.ts";

export const data = {
  eleventyExcludeFromCollections: true,
  permalink: "/robots.txt",
};

export function render() {
  return robotsTxt(isBeta());
}
