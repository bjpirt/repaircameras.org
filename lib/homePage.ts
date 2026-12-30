import type { Browse, BrowseLink, TypeBrowse } from "./browse";
import { MAKES_URL, type Catalog } from "./catalog";
import { OTHER_STYLE } from "./search/filters";

// What the home page shows under its search box: a card for each product type
// with links straight to its commonest styles (or mounts, film or makes), then
// the makes and products with the most documents

const LINKS = 8;
const MAKES = 12;
const PRODUCTS = 10;

export type HomeLink = BrowseLink;
export type TypeCard = HomeLink & { links: BrowseLink[] };
export type HomePage = {
  documents: number;
  products: number;
  types: TypeCard[];
  makes: HomeLink[];
  allMakes: { url: string; count: number };
  mostDocumented: HomeLink[];
};

const names = new Intl.Collator("en", { numeric: true, sensitivity: "base" }).compare;
const byCount = (a: HomeLink, b: HomeLink) => b.count - a.count || names(a.label, b.label);
const most = (links: HomeLink[], limit: number) =>
  links
    .filter((link) => link.count > 0)
    .sort(byCount)
    .slice(0, limit);

// People look for a lens by the camera it fits. Types with no styles are split
// by whatever else they have
function linksInto({ mounts, styles, film, makes }: TypeBrowse): BrowseLink[] {
  const named = styles.filter((s) => new URLSearchParams(s.url.split("?")[1]).get("style") !== OTHER_STYLE);
  return [mounts, named, film, makes].find((links) => links.length > 0) ?? [];
}

export function buildHomePage({ makes, products }: Catalog, { types }: Browse, documents: number): HomePage {
  return {
    documents,
    products: Object.keys(products).length,
    types: types
      .map((type) => ({
        label: type.page.title,
        url: type.page.url,
        count: type.products.length,
        links: most(linksInto(type), LINKS),
      }))
      .sort(byCount),
    makes: most(
      makes.map(({ make, url, types }) => ({
        label: make.name,
        url,
        // One covering two of its products counts once
        count: new Set(types.flatMap((t) => t.products.flatMap((p) => p.documents))).size,
      })),
      MAKES,
    ),
    allMakes: { url: MAKES_URL, count: makes.filter((m) => m.types.length > 0).length },
    mostDocumented: most(
      Object.values(products).map((p) => ({ label: p.title, url: p.url, count: p.documents.length })),
      PRODUCTS,
    ),
  };
}
