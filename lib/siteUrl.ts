// The site's own address: the sitemap, the redirect pages and every page's
// canonical link are built from it.
export const SITE_URL = "https://repaircameras.org";

// A page's full address from its path ("/products/nikon/f2/"). Every page names
// its own as canonical, so Google treats the copy at …/index.html, and pages
// that list the same documents, as one page each rather than duplicates.
export const canonicalUrl = (path: string): string => `${SITE_URL}${path}`;
