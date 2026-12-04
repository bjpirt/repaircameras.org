import { parseFrontmatter, stringifyFrontmatter } from "./frontmatter";
import { CameraPageSchema, type CameraPage } from "./types/cameraPage";

// The top-level site sections that hold item pages
export type Section = "cameras" | "lenses";

// Frontmatter the editor reads and writes. Everything else is carried through
// in otherFrontmatter.
const MANAGED_FIELDS = [
  "manufacturer",
  "model",
  "relatedFiles",
  "relatedLinks",
  "relatedArchives",
  "aliases",
  "troubleshooting",
] as const;

const isManaged = (key: string) =>
  (MANAGED_FIELDS as readonly string[]).includes(key);

// What a new page in each section needs to render and be collected
const sectionDefaults = (section: Section) => ({
  layout: "item.11ty.tsx",
  tags: [section],
});

// An empty `relatedFiles:` in YAML parses as null
const listOrEmpty = (value: unknown) => (value == null ? [] : value);

export function parseItemPage(markdown: string): CameraPage {
  const { attributes, body } = parseFrontmatter(markdown);

  const otherFrontmatter = Object.fromEntries(
    Object.entries(attributes).filter(([key]) => !isManaged(key)),
  );

  const result = CameraPageSchema.safeParse({
    manufacturer: attributes.manufacturer ?? "",
    model: attributes.model ?? "",
    body,
    relatedFiles: listOrEmpty(attributes.relatedFiles),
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

export function serializeItemPage(page: CameraPage, section: Section): string {
  const { body, otherFrontmatter, ...fields } = page;

  return stringifyFrontmatter(
    {
      // Defaults first so an existing page's own layout and tags win
      ...sectionDefaults(section),
      ...otherFrontmatter,
      manufacturer: fields.manufacturer,
      model: fields.model,
      relatedFiles: fields.relatedFiles,
      relatedLinks: fields.relatedLinks,
      relatedArchives: fields.relatedArchives,
      aliases: fields.aliases,
      troubleshooting: fields.troubleshooting,
    },
    body,
  );
}
