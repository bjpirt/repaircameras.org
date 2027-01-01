import { canonicalUrl } from "./siteUrl";

// robots.txt: the site is open to every crawler
export const robotsTxt = (): string => `User-agent: *
Allow: /

Sitemap: ${canonicalUrl("/sitemap.xml")}`;
