import { typeUrl, type Catalog, type ProductPage, type TypePage } from "./catalog";
import type { Taxonomy } from "./schemas/taxonomy";
import { OTHER_STYLE, searchUrl } from "./search/filters";

// Ways into the catalog by what products are. A product type has a page,
// /{type}/, whose styles, lens mounts and film are searches with a filter set:
// /search/?type=film-cameras&style=tlr
// Pure: site/_data/catalog.js adds it to the catalog as `browse`.

const LENSES = "lenses";

export const styleSearch = (type: string, style: string): string =>
  searchUrl({ type, style, ...(type === LENSES && { sort: "focal-length" }) });
// The lenses that fit a mount
export const mountSearch = (mount: string): string => searchUrl({ type: LENSES, mount, sort: "focal-length" });

export type BrowseLink = { label: string; url: string; count: number };
// With its most documented products, each from a different make
export type StyleLink = BrowseLink & { examples: string[] };

export type TypeBrowse = {
  page: TypePage;
  products: ProductPage[];
  styles: StyleLink[];
  mounts: BrowseLink[];
  film: BrowseLink[];
  makes: BrowseLink[];
  mostDocumented: ProductPage[];
};

// lensMounts: the mounts that have lenses to link to
export type Browse = { types: TypeBrowse[]; lensMounts: string[] };

const MOST_DOCUMENTED = 10;
const EXAMPLES = 3;

const names = new Intl.Collator("en", { numeric: true, sensitivity: "base" }).compare;
const byDocuments = (a: ProductPage, b: ProductPage) =>
  b.documents.length - a.documents.length || names(a.title, b.title);

function examples(products: ProductPage[]): string[] {
  const makes = new Set<string>();
  return [...products]
    .sort(byDocuments)
    .filter(({ make }) => !makes.has(make.id) && makes.add(make.id))
    .slice(0, EXAMPLES)
    .map((p) => p.title);
}

export function buildBrowse(catalog: Catalog, taxonomy: Pick<Taxonomy, "styles" | "film" | "mounts">): Browse {
  const some = <T extends BrowseLink>(links: T[]) => links.filter((link) => link.count > 0);

  const types = catalog.types.map((page): TypeBrowse => {
    const type = page.type.slug;
    const products = page.makes.flatMap((m) => m.products);
    const styles = taxonomy.styles.find((s) => s.productType === type)?.styles ?? [];
    const styleLink = (slug: string, label: string, having: ProductPage[]): StyleLink => ({
      label,
      url: styleSearch(type, slug),
      count: having.length,
      examples: examples(having),
    });
    return {
      page,
      products,
      styles:
        styles.length === 0
          ? []
          : some([
              ...styles.map((s) =>
                styleLink(s.slug, s.label, products.filter((p) => p.product.styles?.includes(s.slug))),
              ),
              styleLink(OTHER_STYLE, "Other", products.filter((p) => !p.product.styles?.length)),
            ]),
      mounts:
        type === LENSES
          ? some(
              taxonomy.mounts.map((m) => ({
                label: m.label,
                url: mountSearch(m.slug),
                count: products.filter((p) => p.product.mounts?.includes(m.slug)).length,
              })),
            )
          : [],
      film: some(
        taxonomy.film.map((f) => ({
          label: f.label,
          url: searchUrl({ type, film: f.slug }),
          count: products.filter((p) => p.product.film?.includes(f.slug)).length,
        })),
      ),
      makes: page.makes.map((m) => ({ label: m.title, url: m.url, count: m.products.length })),
      mostDocumented: [...products]
        .sort(byDocuments)
        .filter((p) => p.documents.length > 0)
        .slice(0, MOST_DOCUMENTED),
    };
  });

  const lenses = types.find((t) => t.page.url === typeUrl(LENSES))?.products ?? [];
  return { types, lensMounts: [...new Set(lenses.flatMap((p) => p.product.mounts ?? []))] };
}

// "82 film cameras from 20 makes"
export function countLine(products: ProductPage[], what: string): string {
  const makes = new Set(products.map((p) => p.make.id)).size;
  // Not every type's name can be counted ("Darkroom Equipment")
  const things = products.length === 1 ? "product" : what.endsWith("s") ? what.toLowerCase() : "products";
  return `${products.length.toLocaleString("en")} ${things} from ${makes} ${makes === 1 ? "make" : "makes"}`;
}

export type SpecLine = { label: string; values: { text: string; url?: string }[] };

// A product's specs as its page shows them, linked to searches for more
export function specLines(
  { product, type }: ProductPage,
  { lensMounts }: Browse,
  taxonomy: Pick<Taxonomy, "styles" | "film" | "mounts">,
): SpecLine[] {
  const { styles = [], film = [], mounts = [], focalLength: focal, maxAperture } = product;
  const lens = type.slug === LENSES;
  const ofType = taxonomy.styles.find((s) => s.productType === type.slug)?.styles ?? [];
  const itsMounts = taxonomy.mounts.filter((m) => mounts.includes(m.slug));
  const lines: SpecLine[] = [
    {
      label: "Style",
      values: ofType
        .filter((s) => styles.includes(s.slug))
        .map((s) => ({ text: s.label, url: styleSearch(type.slug, s.slug) })),
    },
    {
      label: "Film",
      values: taxonomy.film
        .filter((f) => film.includes(f.slug))
        .map((f) => ({ text: f.label, url: searchUrl({ type: type.slug, film: f.slug }) })),
    },
    {
      label: "Lens mount",
      values: itsMounts.map((m) => ({ text: m.label, ...(lens && { url: mountSearch(m.slug) }) })),
    },
    {
      label: "Focal length",
      values: focal ? [{ text: focal.min === focal.max ? `${focal.min}mm` : `${focal.min}–${focal.max}mm` }] : [],
    },
    { label: "Maximum aperture", values: maxAperture ? [{ text: `f/${maxAperture}` }] : [] },
    {
      label: "Lenses",
      values: lens
        ? []
        : itsMounts
            .filter((m) => lensMounts.includes(m.slug))
            .map((m) => ({ text: `For the ${m.label} mount`, url: mountSearch(m.slug) })),
    },
  ];
  return lines.filter((line) => line.values.length > 0);
}
