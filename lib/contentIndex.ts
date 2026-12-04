import type { Section } from "./itemPage";
import type IaFile from "./types/IaFile";
import type Link from "./types/Link";
import type PageMetadata from "./types/PageMetadata";
import type Publication from "./types/Publication";

// A summary of everything on the site, published with each build at
// /admin/content-index.json so the admin can search and pick content without
// reading hundreds of files from GitHub. It reflects the last deploy; pages
// being edited are still fetched from GitHub so edits start from the latest.

export type IndexedManufacturer = {
  section: Section;
  slug: string;
  name: string;
};

export type IndexedItem = {
  section: Section;
  manufacturerSlug: string;
  slug: string;
  manufacturer: string;
  model: string;
  aliases: string[];
  relatedArchives: string[];
  relatedLinks: string[];
};

export type IndexedFile = {
  id: string;
  title: string;
  description?: string;
  publication?: string;
  date?: string;
  issue?: string;
  hasThumbnail: boolean;
};

export type IndexedLink = {
  id: string;
  title: string;
  url: string;
};

export type IndexedPublication = {
  id: string;
  title: string;
};

export type ContentIndex = {
  manufacturers: IndexedManufacturer[];
  items: IndexedItem[];
  files: IndexedFile[];
  links: IndexedLink[];
  publications: IndexedPublication[];
};

export type ContentSources = {
  manufacturers: PageMetadata[];
  items: PageMetadata[];
  ia: Record<string, IaFile>;
  links: Record<string, Link>;
  publications: Record<string, Publication>;
};

const SECTIONS: readonly Section[] = ["cameras", "lenses"];

// "/cameras/nikon/fe/" → { section: "cameras", segments: ["nikon", "fe"] }
function locate(url: string): { section: Section; segments: string[] } {
  const [section, ...segments] = url.split("/").filter(Boolean);
  if (!SECTIONS.includes(section as Section)) {
    throw new Error(`${url} isn't in a known section (${SECTIONS.join(", ")})`);
  }
  return { section: section as Section, segments };
}

const byName = (a: string, b: string) =>
  a.localeCompare(b, undefined, { numeric: true, sensitivity: "base" });

const indexManufacturer = (page: PageMetadata): IndexedManufacturer => {
  const { section, segments } = locate(page.url);
  return { section, slug: segments[0], name: page.data.manufacturer ?? segments[0] };
};

const indexItem = (page: PageMetadata): IndexedItem => {
  const { section, segments } = locate(page.url);
  const [manufacturerSlug, slug] = segments;
  return {
    section,
    manufacturerSlug,
    slug,
    manufacturer: page.data.manufacturer ?? manufacturerSlug,
    model: String(page.data.model ?? slug),
    aliases: page.data.aliases ?? [],
    relatedArchives: page.data.relatedArchives ?? [],
    relatedLinks: page.data.relatedLinks ?? [],
  };
};

const indexFile = (file: IaFile): IndexedFile => ({
  id: file.id,
  title: file.title,
  ...(file.description ? { description: file.description } : {}),
  ...(file.publication ? { publication: file.publication } : {}),
  ...(file.date ? { date: file.date } : {}),
  ...(file.issue ? { issue: file.issue } : {}),
  hasThumbnail: file.thumbnail.webp.length > 0,
});

export function buildContentIndex(sources: ContentSources): ContentIndex {
  return {
    manufacturers: sources.manufacturers
      .map(indexManufacturer)
      .sort((a, b) => a.section.localeCompare(b.section) || byName(a.name, b.name)),
    items: sources.items
      .map(indexItem)
      .sort((a, b) => byName(a.manufacturer, b.manufacturer) || byName(a.model, b.model)),
    files: Object.values(sources.ia)
      .map(indexFile)
      .sort((a, b) => byName(a.title, b.title)),
    links: Object.entries(sources.links)
      .map(([id, link]) => ({ id, title: link.title, url: link.url }))
      .sort((a, b) => byName(a.title, b.title)),
    publications: Object.values(sources.publications)
      .map(({ id, title }) => ({ id, title }))
      .sort((a, b) => byName(a.title, b.title)),
  };
}
