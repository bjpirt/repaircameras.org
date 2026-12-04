import { z } from "zod";
import { parseFrontmatter, stringifyFrontmatter } from "./frontmatter";
import type { Section } from "./sections";

// A manufacturer's index page (site/{section}/{slug}/index.md), which lists
// its models in that section
export const ManufacturerPageSchema = z.object({
  name: z.string().trim().min(1, "Manufacturer name is required"),
  body: z.string(),
  // Frontmatter the editor doesn't manage, written back unchanged
  otherFrontmatter: z.record(z.string(), z.unknown()).default({}),
});

export type ManufacturerPage = z.infer<typeof ManufacturerPageSchema>;

// What a new index page needs to render and be collected. Lens manufacturers
// share the layout, pointed at the lenses collection.
const sectionDefaults = (section: Section): Record<string, unknown> => ({
  tags: "manufacturers",
  layout: "manufacturerIndex.11ty.tsx",
  ...(section === "lenses" ? { itemCollection: "lenses", itemLabel: "Lens" } : {}),
});

export function parseManufacturerPage(markdown: string): ManufacturerPage {
  const { attributes, body } = parseFrontmatter(markdown);
  const { manufacturer, ...otherFrontmatter } = attributes;

  const result = ManufacturerPageSchema.safeParse({ name: manufacturer ?? "", body, otherFrontmatter });
  if (!result.success) {
    throw new Error(`Invalid manufacturer page: ${result.error.issues.map((i) => i.message).join(", ")}`);
  }
  return result.data;
}

export function serializeManufacturerPage(page: ManufacturerPage, section: Section): string {
  return stringifyFrontmatter(
    {
      // Defaults first so an existing page's own settings win
      ...sectionDefaults(section),
      ...page.otherFrontmatter,
      manufacturer: page.name,
    },
    page.body,
  );
}
