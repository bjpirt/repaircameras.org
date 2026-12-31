import type { Browse, BrowseLink, TypeBrowse } from "./browse";
import { MAKES_URL, type Catalog } from "./catalog";
import { OTHER_STYLE } from "./search/filters";

// What the home page shows under its search box: a card for each product type
// with links straight to its commonest styles (or film or makes), then
// the makes with the most documents

const LINKS = 8;
// The cards after the first row have one line of links, which is no more than
// this many (style.scss cuts off what doesn't fit)
const FIRST_ROW = 4;
const LINKS_IN_A_LINE = 4;
const MAKES = 12;

// The documents whose covers stand for the publications and the Library:
// colourful ones, which still read when they're small
export const PUBLICATIONS_COVER = "1975-09-spt-journal-september-october-1975";
export const LIBRARY_COVER = "edmund-scientific-collimators-and-collimation";

export type HomeLink = BrowseLink;
export type TypeCard = HomeLink & { links: BrowseLink[] };
export type HomePage = {
  documents: number;
  products: number;
  types: TypeCard[];
  makes: HomeLink[];
  allMakes: { url: string; count: number };
};

const names = new Intl.Collator("en", { numeric: true, sensitivity: "base" }).compare;
const byCount = (a: HomeLink, b: HomeLink) => b.count - a.count || names(a.label, b.label);
const most = (links: HomeLink[], limit: number) =>
  links
    .filter((link) => link.count > 0)
    .sort(byCount)
    .slice(0, limit);

// Types with no styles are split by whatever else they have
function linksInto({ styles, film, makes }: TypeBrowse): BrowseLink[] {
  const named = styles.filter((s) => new URLSearchParams(s.url.split("?")[1]).get("style") !== OTHER_STYLE);
  return [named, film, makes].find((links) => links.length > 0) ?? [];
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
      .sort(byCount)
      .map((card, i) => (i < FIRST_ROW ? card : { ...card, links: card.links.slice(0, LINKS_IN_A_LINE) })),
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
  };
}
