import type { MakePage, MakeTypePage, ProductPage } from "./catalog";
import type { Taxonomy } from "./schemas/taxonomy";
import { OTHER_STYLE, searchUrl } from "./search/filters";

// How a make's page (/products/{make}/) lays its products out: one with a few
// shows each with its documents; one with many shows a section for each type,
// split by style, with the most documented first and links to search for all.
// The page of its products of one type (/{type}/{make}/) is the same, with that
// type's section alone

// The most products a make can have for its page to show their documents. Also
// how many a list on a longer page shows before "All 49"
export const FEW = 12;

export type MakeList = {
  // The section's id, for the links beside the page
  id: string;
  // Absent when a type's products aren't split
  style?: string;
  // The search showing them all, when there are more than the page lists
  all?: string;
  products: ProductPage[];
};
// Without a url on the page about that type alone, which needs no heading for it
export type MakeSection = { id: string; title: string; url?: string; count: number; lists: MakeList[] };

export type MakeLayout = {
  few: boolean;
  products: number;
  documents: number;
  sections: MakeSection[];
};

const names = new Intl.Collator("en", { numeric: true, sensitivity: "base" }).compare;
const byDocuments = (a: ProductPage, b: ProductPage) =>
  b.documents.length - a.documents.length || names(a.product.model, b.product.model);

export function layOutMake({ make, types }: MakePage, taxonomy: Pick<Taxonomy, "styles">): MakeLayout {
  const all = types.flatMap((t) => t.products);
  const few = all.length <= FEW;

  const sections = types.map(({ type, url, products }): MakeSection => {
    const list = (id: string, found: ProductPage[], style?: { slug: string; label: string }): MakeList => ({
      id,
      style: style?.label,
      all:
        !few && found.length > FEW
          ? searchUrl({
              type: type.slug,
              style: style?.slug,
              make: make.id,
              sort: type.slug === "lenses" ? "focal-length" : "name",
            })
          : undefined,
      products: [...found].sort(byDocuments),
    });

    const styles = taxonomy.styles.find((s) => s.productType === type.slug)?.styles ?? [];
    const split = products.length > FEW && styles.length > 0;
    return {
      id: type.slug,
      title: type.label,
      url,
      count: products.length,
      lists: split
        ? // A product with two styles is under each
          [...styles, { slug: OTHER_STYLE, label: "Other" }]
            .map((style) => {
              const having = products.filter(({ product: { styles: its = [] } }) =>
                style.slug === OTHER_STYLE ? its.length === 0 : its.includes(style.slug),
              );
              return list(`${type.slug}-${style.slug}`, having, style);
            })
            .filter((l) => l.products.length > 0)
        : [list(type.slug, products)],
    };
  });

  return {
    few,
    products: all.length,
    documents: new Set(all.flatMap((p) => p.documents)).size,
    sections,
  };
}

export function layOutMakeType(page: MakeTypePage, taxonomy: Pick<Taxonomy, "styles">): MakeLayout {
  const layout = layOutMake({ ...page, types: [page] }, taxonomy);
  return { ...layout, sections: layout.sections.map((s) => ({ ...s, url: undefined })) };
}

const count = (n: number, one: string) => `${n} ${one}${n === 1 ? "" : "s"}`;

// "400 documents for 183 products · also Nikkormat and Nikonos"
export function makeSummary({ products, documents }: MakeLayout, aliases: string[]): string {
  const last = aliases.length - 1;
  const also = last > 0 ? `${aliases.slice(0, last).join(", ")} and ${aliases[last]}` : aliases[0];
  return [
    products === 0 ? "Nothing here yet" : `${count(documents, "document")} for ${count(products, "product")}`,
    also && `also ${also}`,
  ]
    .filter(Boolean)
    .join(" · ");
}
