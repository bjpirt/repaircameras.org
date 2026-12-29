import type { DocumentResult, ProductResult, Results } from "./search";
import { SEARCH_URL, type Labels, type SearchIndex } from "./searchIndex";

// The results page's filters and order. They're kept in the page's address, so
// a filtered search can be linked to, and browsing by style, mount or film is
// a search with nothing typed: /search/?type=film-cameras&style=tlr

export const FILTERS = [
  { key: "type", heading: "Product type" },
  { key: "style", heading: "Style" },
  { key: "make", heading: "Make" },
  { key: "film", heading: "Film" },
  { key: "mount", heading: "Lens mount" },
  { key: "doc", heading: "Document type" },
] as const;

// The style of products with none, of a type that has styles
export const OTHER_STYLE = "other";

export type FilterKey = (typeof FILTERS)[number]["key"];
export type Show = "all" | "products" | "documents";
// Unless one is asked for, by how well they match, then the most documented
export type Sort = "name" | "focal-length";
export type SearchState = { query: string; show: Show; sort?: Sort; chosen: Record<FilterKey, string[]> };

export const noFilters = (): SearchState["chosen"] =>
  Object.fromEntries(FILTERS.map(({ key }) => [key, []])) as unknown as SearchState["chosen"];

export function readState(search: string): SearchState {
  const params = new URLSearchParams(search);
  const show = params.get("show");
  const sort = params.get("sort");
  return {
    query: (params.get("q") ?? "").trim(),
    show: show === "products" || show === "documents" ? show : "all",
    sort: sort === "name" || sort === "focal-length" ? sort : undefined,
    chosen: Object.fromEntries(FILTERS.map(({ key }) => [key, params.getAll(key)])) as SearchState["chosen"],
  };
}

export function writeState({ query, show, sort, chosen }: SearchState): string {
  const params = new URLSearchParams();
  if (query) params.set("q", query);
  if (show !== "all") params.set("show", show);
  for (const { key } of FILTERS) for (const value of chosen[key]) params.append(key, value);
  if (sort) params.set("sort", sort);
  const text = params.toString();
  return text ? `?${text}` : "";
}

// The address of everything passing some filters
export function searchUrl({ sort, ...filters }: Partial<Record<FilterKey, string>> & { sort?: Sort }): string {
  const chosen = noFilters();
  for (const { key } of FILTERS) if (filters[key]) chosen[key] = [filters[key]];
  return SEARCH_URL + writeState({ query: "", show: "all", sort, chosen });
}

export const hasFilters = ({ chosen }: SearchState): boolean => FILTERS.some(({ key }) => chosen[key].length > 0);

export const filterLabels = (index: SearchIndex): Record<FilterKey, Labels> => ({
  type: index.types,
  style: {
    ...Object.fromEntries(Object.entries(index.styles).map(([slug, { label }]) => [slug, label])),
    [OTHER_STYLE]: "Other",
  },
  make: Object.fromEntries(index.makes.map(({ id, name }) => [id, name])),
  film: index.film,
  mount: index.mounts,
  doc: index.docTypes,
});

// What only a product has. A document can cover cameras of several styles, so
// choosing one of these finds products alone
const PRODUCT_FILTERS = ["style", "film", "mount"] as const;

// What's shown, whatever `show` asks for
export const shown = ({ show, chosen }: SearchState): Show =>
  PRODUCT_FILTERS.some((key) => chosen[key].length > 0) ? "products" : show;

type Values = Record<FilterKey, string[]>;

// What the filters look at: a result passes if any one of its sets of values
// does. A document has a set for each product it covers, so one covering a
// Canon lens and a Nikon camera isn't about a Canon camera
const productValues = (p: ProductResult): Values[] => [
  // A product has a kind of document when one covers it
  { type: [p.type], style: p.styles, make: [p.makeId], film: p.film, mount: p.mounts, doc: p.docTypes },
];
const documentValues = ({ docType, covers }: DocumentResult): Values[] => {
  const about = { ...noFilters(), doc: [docType] };
  return covers.length === 0 ? [about] : covers.map(({ make, type }) => ({ ...about, make: [make], type: [type] }));
};

export type FilterOption = { value: string; label: string; count: number; chosen: boolean };
export type FilterGroup = { key: FilterKey; heading: string; options: FilterOption[] };
export type Filtered = Results & {
  groups: FilterGroup[];
  // Whether every product is a lens, so they can go by focal length
  lenses: boolean;
};

const names = new Intl.Collator("en", { numeric: true, sensitivity: "base" }).compare;
const byName = (a: ProductResult, b: ProductResult) => names(`${a.make} ${a.model}`, `${b.make} ${b.model}`);
const last = Number.MAX_VALUE;
// Shortest first, then fastest; those that don't say come last
const byFocalLength = (a: ProductResult, b: ProductResult) =>
  (a.focalLength?.[0] ?? last) - (b.focalLength?.[0] ?? last) ||
  (a.focalLength?.[1] ?? last) - (b.focalLength?.[1] ?? last) ||
  (a.maxAperture ?? last) - (b.maxAperture ?? last) ||
  byName(a, b);

// The results with any of the values chosen in each filter, and the values
// worth offering: each with how many results choosing it would show
export function applyFilters(results: Results, state: SearchState, index: SearchIndex): Filtered {
  const { chosen, sort } = state;
  const show = shown(state);
  const passes = (values: Values, except?: FilterKey) =>
    FILTERS.every(
      ({ key }) => key === except || chosen[key].length === 0 || chosen[key].some((v) => values[key].includes(v)),
    );

  const allProducts = show === "documents" ? [] : results.products.map((p) => ({ item: p, values: productValues(p) }));
  const allDocuments = show === "products" ? [] : results.documents.map((d) => ({ item: d, values: documentValues(d) }));
  const labels = filterLabels(index);
  const styleType = (style: string): string | undefined => index.styles[style]?.type;

  const groups = FILTERS.map(({ key, heading }): FilterGroup => {
    const counts = new Map<string, number>();
    // Choosing a style finds products alone, so only they count towards one
    const counted = (PRODUCT_FILTERS as readonly FilterKey[]).includes(key) ? allProducts : [...allProducts, ...allDocuments];
    for (const { values } of counted) {
      const its = new Set(values.filter((set) => passes(set, key)).flatMap((set) => set[key]));
      for (const v of its) counts.set(v, (counts.get(v) ?? 0) + 1);
    }
    let options = Object.entries(labels[key])
      .map(([value, label]) => ({ value, label, count: counts.get(value) ?? 0, chosen: chosen[key].includes(value) }))
      .filter((o) => o.count > 0 || o.chosen);
    if (key === "style") {
      // Each product type has its own styles, so they're offered for one type
      const types = new Set(
        chosen.type.length > 0 ? chosen.type : options.flatMap((o) => styleType(o.value) ?? []),
      );
      options = options.filter(
        (o) => o.chosen || (types.size === 1 && (o.value === OTHER_STYLE || types.has(styleType(o.value)!))),
      );
    }
    return { key, heading, options };
    // One value to choose narrows nothing
  }).filter(({ options }) => options.length > 1 || options.some((o) => o.chosen));

  const products = allProducts.filter(({ values }) => values.some((set) => passes(set))).map(({ item }) => item);
  const documents = allDocuments.filter(({ values }) => values.some((set) => passes(set))).map(({ item }) => item);
  if (sort) products.sort(sort === "name" ? byName : byFocalLength);
  if (sort === "name") documents.sort((a, b) => names(a.title, b.title));

  return {
    ...results,
    makes: show === "all" && !hasFilters(state) ? results.makes : [],
    products,
    documents,
    groups,
    lenses: products.length > 0 && products.every((p) => p.type === "lenses"),
  };
}

// What a search is for, as its page's heading. With nothing typed it's named
// by its filters: "Twin-lens reflex cameras · 120"
export function describeSearch({ query, chosen }: SearchState, index: SearchIndex): { title: string; description?: string } {
  if (query) return { title: `Results for “${query}”` };
  const labels = filterLabels(index);
  const only = (key: FilterKey) => (chosen[key].length === 1 ? labels[key][chosen[key][0]] : undefined);
  const style = chosen.style.length === 1 ? index.styles[chosen.style[0]] : undefined;
  const type = only("type");
  const parts = [
    only("make"),
    style?.title ?? (only("style") && type ? `Other ${type.toLowerCase()}` : type),
    only("mount") && `${only("mount")} mount`,
    only("film"),
    only("doc"),
  ].filter((part) => part !== undefined);
  return { title: parts.join(" · ") || "Search", description: style?.description };
}
