import { MAKES_URL, type Catalog } from "./catalog";
import type { Document } from "./documents";
import type { Redirect } from "./redirects";

export type CatalogCheck = { broken: string[]; unused: string[] };

// What check-links reports about the generated site: references that would
// break a page (fail CI) and content nothing links to (warnings). A document
// listing a product with no record already fails buildCatalog.
export function checkCatalog(
  catalog: Catalog,
  documents: Document[],
  linkIds: string[],
  redirects: Redirect[],
  otherPages: string[] = [],
): CatalogCheck {
  const broken: string[] = [];
  const unused: string[] = [];
  const links = new Set(linkIds);
  const usedLinks = new Set<string>();

  for (const p of Object.values(catalog.products)) {
    for (const link of p.product.relatedLinks) {
      if (links.has(link)) usedLinks.add(link);
      else broken.push(`data/products/${p.id}.md lists link ${link}, which isn't in site/_data/links/`);
    }
  }

  const pages = new Set([
    ...Object.values(catalog.products).map((p) => p.url),
    ...catalog.makeTypes.map((m) => m.url),
    ...catalog.types.map((t) => t.url),
    ...catalog.makes.map((m) => m.url),
    MAKES_URL,
    ...documents.map((d) => `/files/${d.id}/`),
    ...otherPages,
  ]);
  for (const { from, to } of redirects) {
    if (!pages.has(to)) broken.push(`redirect ${from} goes to ${to}, which the site doesn't build`);
  }

  for (const d of documents) {
    if (d.products.length === 0 && d.related.length === 0 && !d.entry.publication) {
      unused.push(`${d.entry.identifier} is published but lists no product`);
    }
  }
  for (const link of linkIds) {
    if (!usedLinks.has(link)) unused.push(`link ${link} isn't listed by any product`);
  }
  return { broken, unused };
}
