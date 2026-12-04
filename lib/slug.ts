// A slug names a page's file and URL, e.g. "EF 24mm f/2.8" → "ef-24mm-f2-8".
// Slashes are dropped so "f/2.8" reads as "f2-8", and accents are removed so
// "Voigtländer" reads as "voigtlander", matching existing pages.
export const slugify = (text: string): string =>
  text
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .toLowerCase()
    .replace(/\//g, "")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");

export const isValidSlug = (slug: string): boolean => /^[a-z0-9]+(-[a-z0-9]+)*$/.test(slug);
