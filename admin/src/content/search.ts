import type { IndexedItem, IndexedManufacturer } from "@shared/contentIndex";
import type { Section } from "@shared/sections";

// Lowercase without accents, so "voigtlander" finds "Voigtländer"
const normalise = (text: string) =>
  text.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();

// Every word of the query must appear somewhere in the text
const matches = (text: string, query: string) => {
  const haystack = normalise(text);
  return normalise(query)
    .split(/\s+/)
    .filter(Boolean)
    .every((word) => haystack.includes(word));
};

const itemText = (item: IndexedItem) => [item.manufacturer, item.model, ...item.aliases].join(" ");

export interface ManufacturerGroup {
  manufacturer: IndexedManufacturer;
  items: IndexedItem[];
}

// A section's manufacturers with their items, narrowed to those matching the
// query. A manufacturer whose name matches keeps all its items.
export function searchSection(
  manufacturers: IndexedManufacturer[],
  items: IndexedItem[],
  section: Section,
  query: string,
): ManufacturerGroup[] {
  return manufacturers
    .filter((manufacturer) => manufacturer.section === section)
    .map((manufacturer) => {
      const own = items.filter(
        (item) => item.section === section && item.manufacturerSlug === manufacturer.slug,
      );
      const nameMatches = matches(manufacturer.name, query);
      return {
        manufacturer,
        items: nameMatches ? own : own.filter((item) => matches(itemText(item), query)),
        nameMatches,
      };
    })
    .filter((group) => group.nameMatches || group.items.length > 0)
    .map(({ manufacturer, items }) => ({ manufacturer, items }));
}
