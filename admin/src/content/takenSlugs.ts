import type { ContentIndex } from "@shared/contentIndex";
import type { Section } from "@shared/sections";

// What already exists in a section, so a new page or manufacturer can't
// overwrite it. The index can be behind the draft, so editors also check
// GitHub before creating anything.
export interface TakenSlugs {
  // "manufacturerSlug/slug" for every item
  items: Set<string>;
  manufacturers: Set<string>;
  // Ids of Internet Archive file entries (shared by every section)
  files: Set<string>;
}

export const NOTHING_TAKEN: TakenSlugs = { items: new Set(), manufacturers: new Set(), files: new Set() };

export function takenSlugs(index: ContentIndex | null, section: Section): TakenSlugs {
  if (!index) return NOTHING_TAKEN;
  return {
    items: new Set(
      index.items.filter((i) => i.section === section).map((i) => `${i.manufacturerSlug}/${i.slug}`),
    ),
    manufacturers: new Set(index.manufacturers.filter((m) => m.section === section).map((m) => m.slug)),
    files: new Set(index.files.map((file) => file.id)),
  };
}
