import { isValidSlug } from "@shared/slug";

// "new" would clash with the admin's /{section}/new route
const RESERVED_SLUGS = new Set(["new"]);

// Problems with a slug a contributor has chosen for a new page or manufacturer
export function slugErrors(label: string, slug: string): string[] {
  if (!slug) return [`${label} is required`];
  if (!isValidSlug(slug)) return [`${label} must be lowercase letters and numbers separated by hyphens`];
  if (RESERVED_SLUGS.has(slug)) return [`${label} can't be "${slug}"`];
  return [];
}
