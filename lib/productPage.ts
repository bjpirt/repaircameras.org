import type { Catalog, ProductPage } from "./catalog";
import type { Make } from "./schemas/records";
import type IaFile from "./types/IaFile";
import { relatedFilesFor } from "./relatedFiles";

// What a product's page shows around its description: its documents in two
// groups, the products those related to it cover, and similar ones of its make

// The most similar products listed beside the page
export const SIMILAR = 6;

export type ProductDocuments = { fromMake: IaFile[]; independent: IaFile[] };

// Made once, as localeCompare() with options is slow enough to hold up the build
const sameName = new Intl.Collator("en", { sensitivity: "base" }).compare;
const titles = new Intl.Collator("en", { numeric: true, sensitivity: "base" }).compare;
const byTitle = (a: ProductPage, b: ProductPage) => titles(a.title, b.title);

// A document is the make's own when its author is the make, by its name or one
// of its other names. One with no author can't be said to be, so it's with the
// independent ones. Each group is alphabetical by title
export function groupDocuments(ids: string[], make: Make, ia: Record<string, IaFile>): ProductDocuments {
  const names = [make.name, ...make.aliases];
  const isFromMake = ({ author }: IaFile) => !!author && names.some((name) => sameName(name, author.trim()) === 0);
  const files = relatedFilesFor(ids, ia);
  return { fromMake: files.filter(isFromMake), independent: files.filter((f) => !isFromMake(f)) };
}

// The products it goes with: a body's motor drives and finders, and the bodies
// a motor drive fits. They come from the documents: one that covers either and
// is related to the other
export function goesWith(page: ProductPage, { listedBy, products }: Pick<Catalog, "listedBy" | "products">): ProductPage[] {
  const ids = new Set([
    ...page.related.flatMap((id) => listedBy[id].documents),
    ...page.documents.flatMap((id) => listedBy[id].related),
  ]);
  ids.delete(page.id);
  return [...ids].map((id) => products[id]).sort(byTitle);
}

// Others of its make and type that share a style with it (any, when it has no
// style), the most documented first. Those nothing covers are left out
export function similarProducts(page: ProductPage, { makeTypes }: Pick<Catalog, "makeTypes">): ProductPage[] {
  const styles = page.product.styles ?? [];
  const ofItsKind = makeTypes.find((m) => m.make.id === page.make.id && m.type.slug === page.type.slug);
  return (ofItsKind?.products ?? [])
    .filter(
      (other) =>
        other.id !== page.id &&
        other.documents.length > 0 &&
        (styles.length === 0 || other.product.styles?.some((s) => styles.includes(s))),
    )
    .sort((a, b) => b.documents.length - a.documents.length || byTitle(a, b))
    .slice(0, SIMILAR);
}
