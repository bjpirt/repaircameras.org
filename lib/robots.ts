import { canonicalUrl } from "./siteUrl";

// robots.txt: the live site is open to every crawler, the beta to none
export const robotsTxt = (beta: boolean): string =>
  beta
    ? `User-agent: *
Disallow: /`
    : `User-agent: *
Allow: /

Sitemap: ${canonicalUrl("/sitemap.xml")}`;
