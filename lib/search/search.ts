import { makeUrl, productUrl } from "../catalog";
import { compact, matchMisspelled, matchWord, prepare, queryWords, type Text } from "./match";
import { OTHER_STYLE } from "./filters";
import type { SearchIndex } from "./searchIndex";

// Searching the index in the browser: makes, products and documents matching a
// query, best first, and narrowed by the results page's filters

export type MakeResult = { url: string; name: string; products: number };

export type ProductResult = {
  url: string;
  make: string;
  makeId: string;
  model: string;
  type: string;
  styles: string[];
  film: string[];
  mounts: string[];
  focalLength?: [number, number];
  maxAperture?: number;
  documents: number;
  docTypes: string[];
};

export type DocumentResult = {
  url: string;
  title: string;
  docType: string;
  author?: string;
  thumbnail?: string;
  // Of the products it covers
  types: string[];
  makes: string[];
  styles: string[];
  film: string[];
  mounts: string[];
};

export type Results = {
  makes: MakeResult[];
  products: ProductResult[];
  documents: DocumentResult[];
  // Nothing matched as typed, so these are for words spelt nearly the same
  misspelled: boolean;
};

// Part of what an entry is found by, and how much a match there counts
type Field = { text: Text; weight: number; spelling?: true };
type Entry<T> = { result: T; name: string; fields: Field[]; exact: Set<string>; documents: number };

export type Searcher = {
  search(query: string): Results;
  // The page of the one product a query names in full ("nikon f3")
  exactProduct(query: string): string | undefined;
};

// Words that say nothing about which camera or document is wanted
const FILLER = new Set(["a", "an", "and", "camera", "cameras", "for", "of", "pdf", "the"]);

const unique = (values: string[]): string[] => [...new Set(values)];
const byName = new Intl.Collator("en", { numeric: true, sensitivity: "base" }).compare;

export function createSearcher(index: SearchIndex): Searcher {
  const field = (text: string, weight: number): Field => ({ text: prepare(text), weight });
  // Names, which are worth correcting the spelling of
  const nameField = (text: string, weight: number): Field => ({ ...field(text, weight), spelling: true });

  const covering = index.products.map((): number[] => []);
  index.documents.forEach((d, i) => d.products?.forEach((p) => covering[p].push(i)));
  const productsOf = index.makes.map(() => 0);
  index.products.forEach((p) => productsOf[p.make]++);

  const makes = index.makes.map((make, i): Entry<MakeResult> => ({
    result: { url: makeUrl(make.id), name: make.name, products: productsOf[i] },
    name: make.name,
    fields: [nameField(make.name, 1), ...(make.aliases ?? []).map((alias) => nameField(alias, 0.9))],
    exact: new Set([make.name, ...(make.aliases ?? [])].map(compact)),
    documents: productsOf[i],
  }));

  // The types whose products are sorted into styles
  const styled = new Set(Object.values(index.styles).map((s) => s.type));

  const products = index.products.map((p, i): Entry<ProductResult> => {
    const make = index.makes[p.make];
    const { styles = [], film = [], mounts = [], aliases = [] } = p;
    const names = [p.model, ...aliases];
    const specs = [
      index.types[p.type],
      ...styles.map((s) => index.styles[s].label),
      ...film.map((f) => index.film[f]),
      ...mounts.map((m) => index.mounts[m]),
    ];
    return {
      result: {
        url: productUrl(p.id),
        make: make.name,
        makeId: make.id,
        model: p.model,
        type: p.type,
        styles: styles.length === 0 && styled.has(p.type) ? [OTHER_STYLE] : styles,
        film,
        mounts,
        focalLength: p.focalLength,
        maxAperture: p.maxAperture,
        documents: covering[i].length,
        docTypes: unique(covering[i].map((d) => index.documents[d].type)),
      },
      name: `${make.name} ${p.model}`,
      fields: [
        nameField(`${make.name} ${p.model}`, 1),
        ...aliases.map((alias) => nameField(alias, 0.95)),
        ...(make.aliases ?? []).map((alias) => nameField(alias, 0.9)),
        ...specs.map((spec) => field(spec, 0.6)),
      ],
      exact: new Set(
        [make.name, ...(make.aliases ?? [])].flatMap((m) => names.map((name) => compact(`${m} ${name}`))),
      ),
      documents: covering[i].length,
    };
  });

  const documents = index.documents.map((d): Entry<DocumentResult> => {
    const covered = (d.products ?? []).map((p) => products[p]);
    const all = (key: "styles" | "film" | "mounts") => unique(covered.flatMap((p) => p.result[key]));
    return {
      result: {
        url: `/files/${d.id}/`,
        title: d.title,
        docType: d.type,
        author: d.author,
        thumbnail: d.thumbnail,
        types: unique(covered.map((p) => p.result.type)),
        makes: unique(covered.map((p) => p.result.makeId)),
        styles: all("styles"),
        film: all("film"),
        mounts: all("mounts"),
      },
      name: d.title,
      fields: [
        nameField(d.title, 1),
        field(index.docTypes[d.type] ?? d.type, 0.8),
        ...(d.author ? [field(d.author, 0.8)] : []),
        // A document about several cameras is found by each of them, and by
        // what they are ("light meter")
        ...covered.flatMap((p) => p.fields.map((f) => ({ ...f, weight: f.weight * 0.7 }))),
      ],
      exact: new Set([compact(d.title)]),
      documents: 0,
    };
  });

  // "repair manual" says which document is wanted, not which camera
  const documentWords = new Set(
    Object.values(index.docTypes).flatMap((label) => queryWords(label).flatMap((word) => [word, `${word}s`])),
  );

  const score = (entry: Entry<unknown>, word: string, misspelled: boolean): number =>
    Math.max(
      0,
      ...entry.fields.map((f) =>
        f.weight * (matchWord(f.text, word) || (misspelled && f.spelling ? matchMisspelled(f.text, word) : 0)),
      ),
    );

  // The entries matching every word, best first; then those with the most
  // documents. Optional words only change the order.
  function rank<T>(entries: Entry<T>[], words: string[], optional: string[], misspelled: boolean): T[] {
    const typed = [...words, ...optional].join("");
    const found: { entry: Entry<T>; score: number }[] = [];
    for (const entry of entries) {
      const scores = words.map((word) => score(entry, word, misspelled));
      if (scores.includes(0)) continue;
      const total =
        [...scores, ...optional.map((word) => score(entry, word, false))].reduce((a, b) => a + b, 0) /
        Math.max(1, words.length + optional.length);
      found.push({ entry, score: Math.round((total + (entry.exact.has(typed) ? 1 : 0)) * 100) });
    }
    return found
      .sort(
        (a, b) =>
          b.score - a.score || b.entry.documents - a.entry.documents || byName(a.entry.name, b.entry.name),
      )
      .map(({ entry }) => entry.result);
  }

  function search(query: string): Results {
    const typed = queryWords(query);
    const meaningful = typed.filter((word) => !FILLER.has(word));
    const words = meaningful.length > 0 ? meaningful : typed;
    const about = words.filter((word) => !documentWords.has(word));
    const kind = words.filter((word) => documentWords.has(word));

    const run = (misspelled: boolean): Results => ({
      // With no words, every product and document, for the filters to narrow
      makes: about.length > 0 && kind.length === 0 ? rank(makes, about, [], misspelled) : [],
      products: about.length > 0 || words.length === 0 ? rank(products, about, [], misspelled) : [],
      documents: about.length > 0 ? rank(documents, about, kind, misspelled) : rank(documents, kind, [], misspelled),
      misspelled,
    });

    const results = run(false);
    const nothing = results.makes.length + results.products.length + results.documents.length === 0;
    return nothing && words.length > 0 ? run(true) : results;
  }

  function exactProduct(query: string): string | undefined {
    const typed = compact(query);
    const found = products.filter((p) => p.exact.has(typed));
    return found.length === 1 ? found[0].result.url : undefined;
  }

  return { search, exactProduct };
}
