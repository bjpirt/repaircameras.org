import type { IndexedMake, IndexedProduct } from "@shared/contentIndex";

// Lowercase without accents, so "voigtlander" finds "Voigtländer"
const normalise = (text: string) =>
  text.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();

// Every word of the query must appear somewhere in the text
export const matches = (text: string, query: string) => {
  const haystack = normalise(text);
  return normalise(query)
    .split(/\s+/)
    .filter(Boolean)
    .every((word) => haystack.includes(word));
};

const productText = (product: IndexedProduct) =>
  [product.makeName, product.model, ...product.aliases, product.id].join(" ");

export interface MakeGroup {
  make: IndexedMake;
  products: IndexedProduct[];
}

// Makes with their products, narrowed to those matching the query. A make
// whose name or alias matches keeps all its products.
export function searchProducts(makes: IndexedMake[], products: IndexedProduct[], query: string): MakeGroup[] {
  return makes
    .map((make) => {
      const own = products.filter((product) => product.make === make.id);
      const nameMatches = matches([make.name, ...make.aliases].join(" "), query);
      return { make, products: nameMatches ? own : own.filter((p) => matches(productText(p), query)), nameMatches };
    })
    .filter((group) => group.nameMatches || group.products.length > 0)
    .map(({ make, products }) => ({ make, products }));
}
