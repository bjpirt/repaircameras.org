import { redirectList, redirectPage } from "../lib/redirects.ts";

const SITE_URL = "https://repaircameras.org";

// A page at each old URL in _data/redirects.json, sending visitors to the new one.
// Left out of collections, so the sitemap lists only the new URLs.
export const data = {
  pagination: {
    data: "redirects",
    size: 1,
    alias: "redirect",
    before: (redirects) => redirectList(redirects),
  },
  eleventyExcludeFromCollections: true,
  permalink: ({ redirect }) => redirect.from,
};

export function render({ redirect }) {
  return redirectPage(redirect.to, SITE_URL);
}
