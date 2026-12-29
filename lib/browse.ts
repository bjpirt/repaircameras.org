import { makeTypeUrl, typeUrl, type Catalog, type ProductPage, type TypePage } from "./catalog";
import type { Taxonomy } from "./schemas/taxonomy";

// The pages for browsing the catalog by what products are:
//   /{type}/                     its styles, mounts, film, makes and most
//                                documented products
//   /{type}/styles/{style}/      the products of a style, by make
//   /{type}/styles/other/        those with no style, of a type that has them
//   /lenses/mounts/{mount}/      a mount's lenses, by style, and the bodies
//                                that take it
// Pure: site/_data/catalog.js adds it to the catalog as `browse`.

export const OTHER = "other";
export const styleUrl = (type: string, style: string) => `${typeUrl(type)}styles/${style}/`;
export const mountUrl = (mount: string) => `${typeUrl("lenses")}mounts/${mount}/`;

export type BrowseLink = { label: string; url: string; count: number };

// Products under a heading. They're in the list's first order; `second` is
// where each goes in its other one
export type BrowseSection = {
  title: string;
  url?: string;
  second: number;
  products: { page: ProductPage; second: number }[];
};

export type FilterKey = "make" | "film" | "mount";
export type BrowseFilter = {
  key: FilterKey;
  heading: string;
  options: { value: string; label: string; count: number }[];
};

export type StylePage = {
  type: ProductPage["type"];
  slug: string;
  label: string;
  title: string;
  description?: string;
  url: string;
  products: ProductPage[];
  sections: BrowseSection[];
  orders: [string, string];
  filters: BrowseFilter[];
  // Its most documented products, each from a different make
  examples: string[];
};

export type MountPage = {
  slug: string;
  label: string;
  note?: string;
  url: string;
  lenses: ProductPage[];
  sections: BrowseSection[];
  orders: [string, string];
  filters: BrowseFilter[];
  bodies: BrowseSection[];
  bodyCount: number;
};

export type TypeBrowse = {
  page: TypePage;
  products: ProductPage[];
  styles: StylePage[];
  mounts: BrowseLink[];
  film: BrowseLink[];
  makes: BrowseLink[];
  mostDocumented: ProductPage[];
};

export type Browse = { types: TypeBrowse[]; styles: StylePage[]; mounts: MountPage[] };

const MOST_DOCUMENTED = 10;
const EXAMPLES = 3;

type Order<T> = (a: T, b: T) => number;
const names = new Intl.Collator("en", { numeric: true, sensitivity: "base" }).compare;
const documentCount = (products: ProductPage[]) => products.reduce((sum, p) => sum + p.documents.length, 0);

const byTitle: Order<ProductPage> = (a, b) => names(a.title, b.title);
const byDocuments: Order<ProductPage> = (a, b) => b.documents.length - a.documents.length || byTitle(a, b);
const last = Number.MAX_VALUE;
// Shortest first, then fastest; those that don't say come last
const byFocalLength: Order<ProductPage> = ({ product: a, ...pageA }, { product: b, ...pageB }) =>
  (a.focalLength?.min ?? last) - (b.focalLength?.min ?? last) ||
  (a.focalLength?.max ?? last) - (b.focalLength?.max ?? last) ||
  (a.maxAperture ?? last) - (b.maxAperture ?? last) ||
  names(pageA.title, pageB.title);

type Group = { title: string; url?: string; products: ProductPage[] };
const groupsByTitle: Order<Group> = (a, b) => names(a.title, b.title);
const groupsByDocuments: Order<Group> = (a, b) =>
  documentCount(b.products) - documentCount(a.products) || groupsByTitle(a, b);

// Sorted by the first orders, each knowing its place in the second ones.
// Groups with no order of their own stay as given
function sections(
  groups: Group[],
  products: [Order<ProductPage>, Order<ProductPage>],
  order?: [Order<Group>, Order<Group>],
): BrowseSection[] {
  const placed = <T>(items: T[], [first, second]: [Order<T>, Order<T>]) => {
    const seconds = [...items].sort(second);
    return [...items].sort(first).map((item) => ({ item, second: seconds.indexOf(item) }));
  };
  const same = () => 0;
  return placed(groups, order ?? [same, same]).map(({ item: group, second }) => ({
    title: group.title,
    url: group.url,
    second,
    products: placed(group.products, products).map(({ item, second }) => ({ page: item, second })),
  }));
}

function groupByMake(products: ProductPage[], type?: string): Group[] {
  const groups = new Map<string, Group>();
  for (const p of products) {
    const group = groups.get(p.make.id) ?? {
      title: p.make.name,
      url: type && makeTypeUrl(type, p.make.id),
      products: [],
    };
    group.products.push(p);
    groups.set(p.make.id, group);
  }
  return [...groups.values()];
}

export const filterValues = (p: ProductPage, key: FilterKey): string[] =>
  key === "make" ? [p.make.id] : ((key === "film" ? p.product.film : p.product.mounts) ?? []);

export function buildBrowse(catalog: Catalog, taxonomy: Pick<Taxonomy, "styles" | "film" | "mounts">): Browse {
  const all = Object.values(catalog.products);

  const filter = (key: FilterKey, heading: string, products: ProductPage[], values: [string, string][]): BrowseFilter => ({
    key,
    heading,
    options: values
      .map(([value, label]) => ({
        value,
        label,
        count: products.filter((p) => filterValues(p, key).includes(value)).length,
      }))
      .filter((o) => o.count > 0),
  });
  const filters = (products: ProductPage[], keys: FilterKey[]): BrowseFilter[] => {
    const makes = new Map(products.map((p) => [p.make.id, p.make.name]));
    const values: Record<FilterKey, [string, [string, string][]]> = {
      make: ["Make", [...makes].sort((a, b) => names(a[1], b[1]))],
      film: ["Film", taxonomy.film.map((f) => [f.slug, f.label])],
      mount: ["Lens mount", taxonomy.mounts.map((m) => [m.slug, m.label])],
    };
    // One value to choose narrows nothing
    return keys.map((key) => filter(key, values[key][0], products, values[key][1])).filter((f) => f.options.length > 1);
  };

  const stylesOf = (type: string) => taxonomy.styles.find((s) => s.productType === type)?.styles ?? [];

  const stylePages = ({ type }: TypePage): StylePage[] => {
    const styles = stylesOf(type.slug);
    if (styles.length === 0) return [];
    const ofType = all.filter((p) => p.type.slug === type.slug);
    const other = { slug: OTHER, label: "Other", title: `Other ${type.label.toLowerCase()}`, description: undefined };
    return [...styles, other]
      .map((style): StylePage => {
        const products = ofType.filter(({ product: { styles = [] } }) =>
          style.slug === OTHER ? styles.length === 0 : styles.includes(style.slug),
        );
        const groups = groupByMake(products, type.slug);
        const examples = groups.map((g) => [...g.products].sort(byDocuments)[0]).sort(byDocuments);
        const lenses = type.slug === "lenses";
        return {
          type,
          ...style,
          url: styleUrl(type.slug, style.slug),
          products,
          sections: lenses
            ? sections(groups, [byFocalLength, byDocuments], [groupsByTitle, groupsByDocuments])
            : sections(groups, [byDocuments, byTitle], [groupsByDocuments, groupsByTitle]),
          orders: lenses ? ["Focal length", "Most documented"] : ["Most documented", "A–Z"],
          filters: filters(products, ["make", "film", "mount"]),
          examples: examples.slice(0, EXAMPLES).map((p) => p.title),
        };
      })
      .filter((page) => page.products.length > 0);
  };

  const mounts = taxonomy.mounts
    .map((mount): MountPage => {
      const fitting = all.filter((p) => p.product.mounts?.includes(mount.slug));
      const lenses = fitting.filter((p) => p.type.slug === "lenses");
      const bodies = fitting.filter((p) => p.type.slug !== "lenses");
      // A lens with two styles (a macro zoom) is under each
      const groups = [...stylesOf("lenses"), { slug: OTHER, label: "Other" }]
        .map(({ slug, label }) => ({
          title: label,
          url: styleUrl("lenses", slug),
          products: lenses.filter(({ product: { styles = [] } }) =>
            slug === OTHER ? styles.length === 0 : styles.includes(slug),
          ),
        }))
        .filter((g) => g.products.length > 0);
      return {
        slug: mount.slug,
        label: mount.label,
        note: mount.note,
        url: mountUrl(mount.slug),
        lenses,
        sections: sections(groups, [byFocalLength, byDocuments]),
        orders: ["Focal length", "Most documented"],
        filters: filters(lenses, ["make"]),
        bodies: sections(groupByMake(bodies), [byTitle, byTitle], [groupsByTitle, groupsByTitle]),
        bodyCount: bodies.length,
      };
    })
    // It's a page of lenses: a mount only bodies have has nothing to show
    .filter((page) => page.lenses.length > 0);

  const types = catalog.types.map((page): TypeBrowse => {
    const products = page.makes.flatMap((m) => m.products);
    return {
      page,
      products,
      styles: stylePages(page),
      mounts:
        page.type.slug === "lenses"
          ? mounts.map((m) => ({ label: m.label, url: m.url, count: m.lenses.length }))
          : [],
      // Film has no pages of its own, so these are searches
      film: taxonomy.film
        .map((f) => ({
          label: f.label,
          url: `/search/?show=products&type=${page.type.slug}&film=${f.slug}`,
          count: products.filter((p) => p.product.film?.includes(f.slug)).length,
        }))
        .filter((f) => f.count > 0),
      makes: page.makes.map((m) => ({ label: m.title, url: m.url, count: m.products.length })),
      mostDocumented: [...products]
        .sort(byDocuments)
        .filter((p) => p.documents.length > 0)
        .slice(0, MOST_DOCUMENTED),
    };
  });

  return { types, styles: types.flatMap((t) => t.styles), mounts };
}

export const browseUrls = ({ styles, mounts }: Browse): string[] => [...styles, ...mounts].map((p) => p.url);

// "82 film cameras from 20 makes"
export function countLine(products: ProductPage[], what: string): string {
  const makes = new Set(products.map((p) => p.make.id)).size;
  // Not every type's name can be counted ("Darkroom Equipment")
  const things = products.length === 1 ? "product" : what.endsWith("s") ? what.toLowerCase() : "products";
  return `${products.length.toLocaleString("en")} ${things} from ${makes} ${makes === 1 ? "make" : "makes"}`;
}

export type SpecLine = { label: string; values: { text: string; url?: string }[] };

// A product's specs as its page shows them, linked to the pages that list more
export function specLines({ product, type }: ProductPage, browse: Browse, taxonomy: Pick<Taxonomy, "film" | "mounts">): SpecLine[] {
  const { styles = [], film = [], mounts = [], focalLength: focal, maxAperture } = product;
  const lens = type.slug === "lenses";
  const lines: SpecLine[] = [
    {
      label: "Style",
      values: browse.styles
        .filter((s) => s.type.slug === type.slug && styles.includes(s.slug))
        .map((s) => ({ text: s.label, url: s.url })),
    },
    {
      label: "Film",
      values: taxonomy.film.filter((f) => film.includes(f.slug)).map((f) => ({ text: f.label })),
    },
    {
      label: "Lens mount",
      values: taxonomy.mounts
        .filter((m) => mounts.includes(m.slug))
        .map((m) => ({ text: m.label, url: lens ? browse.mounts.find((page) => page.slug === m.slug)?.url : undefined })),
    },
    {
      label: "Focal length",
      values: focal ? [{ text: focal.min === focal.max ? `${focal.min}mm` : `${focal.min}–${focal.max}mm` }] : [],
    },
    { label: "Maximum aperture", values: maxAperture ? [{ text: `f/${maxAperture}` }] : [] },
  ];
  if (!lens) {
    const fitting = browse.mounts.filter((m) => mounts.includes(m.slug));
    lines.push({
      label: "Lenses",
      values: fitting.map((m) => ({ text: `For the ${m.label} mount`, url: m.url })),
    });
  }
  return lines.filter((line) => line.values.length > 0);
}
