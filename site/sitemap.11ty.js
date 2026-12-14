import { canonicalUrl } from "../lib/siteUrl.ts";

export const data = {
  eleventyExcludeFromCollections: true,
  permalink: "/sitemap.xml",
};

function urlEntry(url, lastmod) {
  return `  <url>\n    <loc>${url}</loc>${lastmod ? `\n    <lastmod>${lastmod}</lastmod>` : ""}\n  </url>`;
}

export function render({ collections }) {
  // All HTML pages (cameras, manufacturer indexes, content pages)
  const pages = collections.all
    .filter((item) => !item.data.eleventyExcludeFromCollections)
    .filter((item) => item.url)
    .map((item) => {
      const url = canonicalUrl(item.url);
      const lastmod = item.date ? item.date.toISOString().split("T")[0] : "";
      return urlEntry(url, lastmod);
    });

  const allEntries = pages.join("\n");

  return `<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
${allEntries}
</urlset>`;
}
