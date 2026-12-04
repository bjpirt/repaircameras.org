import { parseFrontmatter, stringifyFrontmatter } from "./frontmatter";
import type { Section } from "./sections";
import { ItemPageSchema, type ItemPage } from "./types/itemPage";

// Frontmatter the editor reads and writes. Everything else is carried through
// in otherFrontmatter.
const MANAGED_FIELDS = [
  "manufacturer",
  "model",
  "relatedLinks",
  "relatedArchives",
  "aliases",
  "troubleshooting",
] as const;

// Locally hosted PDFs were listed under relatedFiles. Files now all live on
// the Internet Archive, so an empty list is dropped and a non-empty one is an
// error rather than silently lost.
const RETIRED_FIELDS = ["relatedFiles"];

const isManaged = (key: string) =>
  (MANAGED_FIELDS as readonly string[]).includes(key) || RETIRED_FIELDS.includes(key);

// What a new page in each section needs to render and be collected
const sectionDefaults = (section: Section) => ({
  layout: "item.11ty.tsx",
  tags: [section],
});

// An empty list in YAML (e.g. `relatedLinks:`) parses as null
const listOrEmpty = (value: unknown) => (value == null ? [] : value);

export function parseItemPage(markdown: string): ItemPage {
  const { attributes, body } = parseFrontmatter(markdown);

  const files = listOrEmpty(attributes.relatedFiles);
  if (Array.isArray(files) && files.length > 0) {
    throw new Error(
      "This page lists local files under relatedFiles, which the site no longer supports. " +
        "Move them to the Internet Archive and list them under relatedArchives.",
    );
  }

  const otherFrontmatter = Object.fromEntries(
    Object.entries(attributes).filter(([key]) => !isManaged(key)),
  );

  const result = ItemPageSchema.safeParse({
    manufacturer: attributes.manufacturer ?? "",
    model: attributes.model ?? "",
    body,
    relatedLinks: listOrEmpty(attributes.relatedLinks),
    relatedArchives: listOrEmpty(attributes.relatedArchives),
    aliases: listOrEmpty(attributes.aliases),
    troubleshooting: listOrEmpty(attributes.troubleshooting),
    otherFrontmatter,
  });

  if (!result.success) {
    throw new Error(`Invalid page data: ${result.error.message}`);
  }
  return result.data;
}

export function serializeItemPage(page: ItemPage, section: Section): string {
  const { body, otherFrontmatter, ...fields } = page;

  return stringifyFrontmatter(
    {
      // Defaults first so an existing page's own layout and tags win
      ...sectionDefaults(section),
      ...otherFrontmatter,
      manufacturer: fields.manufacturer,
      model: fields.model,
      relatedLinks: fields.relatedLinks,
      relatedArchives: fields.relatedArchives,
      aliases: fields.aliases,
      troubleshooting: fields.troubleshooting,
    },
    body,
  );
}
