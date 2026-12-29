import type { DocumentResult, ProductResult, Results } from "./search";
import type { Labels, SearchIndex } from "./searchIndex";

// The results page's filters. Each is kept in the page's address, so a
// filtered search can be linked to: /search/?type=film-cameras&film=120

export const FILTERS = [
  { key: "type", heading: "Product type", labels: "types" },
  { key: "style", heading: "Style", labels: "styles" },
  { key: "film", heading: "Film", labels: "film" },
  { key: "mount", heading: "Lens mount", labels: "mounts" },
  { key: "doc", heading: "Document type", labels: "docTypes" },
] as const satisfies { key: string; heading: string; labels: keyof SearchIndex }[];

export type FilterKey = (typeof FILTERS)[number]["key"];
export type Show = "all" | "products" | "documents";
export type SearchState = { query: string; show: Show; chosen: Record<FilterKey, string[]> };

export function readState(search: string): SearchState {
  const params = new URLSearchParams(search);
  const show = params.get("show");
  return {
    query: (params.get("q") ?? "").trim(),
    show: show === "products" || show === "documents" ? show : "all",
    chosen: Object.fromEntries(FILTERS.map(({ key }) => [key, params.getAll(key)])) as SearchState["chosen"],
  };
}

export function writeState({ query, show, chosen }: SearchState): string {
  const params = new URLSearchParams();
  if (query) params.set("q", query);
  if (show !== "all") params.set("show", show);
  for (const { key } of FILTERS) for (const value of chosen[key]) params.append(key, value);
  const text = params.toString();
  return text ? `?${text}` : "";
}

export const hasFilters = ({ chosen }: SearchState): boolean => FILTERS.some(({ key }) => chosen[key].length > 0);

const productValues = (p: ProductResult): Record<FilterKey, string[]> => ({
  type: [p.type],
  style: p.styles,
  film: p.film,
  mount: p.mounts,
  // A product has a kind of document when one covers it
  doc: p.docTypes,
});
const documentValues = (d: DocumentResult): Record<FilterKey, string[]> => ({
  type: d.types,
  style: d.styles,
  film: d.film,
  mount: d.mounts,
  doc: [d.docType],
});

export type FilterOption = { value: string; label: string; count: number; chosen: boolean };
export type FilterGroup = { key: FilterKey; heading: string; options: FilterOption[] };
export type Filtered = Results & { groups: FilterGroup[] };

// The results with any of the values chosen in each filter, and the values
// worth offering: each with how many results choosing it would show
export function applyFilters(results: Results, state: SearchState, index: SearchIndex): Filtered {
  const { chosen, show } = state;
  const passes = (values: Record<FilterKey, string[]>, except?: FilterKey) =>
    FILTERS.every(
      ({ key }) => key === except || chosen[key].length === 0 || chosen[key].some((v) => values[key].includes(v)),
    );

  const products = show === "documents" ? [] : results.products.map((p) => ({ item: p, values: productValues(p) }));
  const documents = show === "products" ? [] : results.documents.map((d) => ({ item: d, values: documentValues(d) }));

  const groups = FILTERS.map(({ key, heading, labels }): FilterGroup => {
    const counts = new Map<string, number>();
    for (const { values } of [...products, ...documents]) {
      if (passes(values, key)) for (const v of values[key]) counts.set(v, (counts.get(v) ?? 0) + 1);
    }
    const options = Object.entries(index[labels] as Labels)
      .map(([value, label]) => ({
        value,
        label,
        count: counts.get(value) ?? 0,
        chosen: chosen[key].includes(value),
      }))
      .filter((o) => o.count > 0 || o.chosen);
    return { key, heading, options };
  }).filter(({ key, options }) => {
    if (options.some((o) => o.chosen)) return true;
    // Each product type has its own styles, so they wait until there's one type
    if (key === "style" && new Set(options.map((o) => o.value.split("/")[0])).size > 1) return false;
    // One value to choose narrows nothing
    return options.length > 1;
  });

  return {
    ...results,
    makes: show === "all" && !hasFilters(state) ? results.makes : [],
    products: products.filter(({ values }) => passes(values)).map(({ item }) => item),
    documents: documents.filter(({ values }) => passes(values)).map(({ item }) => item),
    groups,
  };
}
