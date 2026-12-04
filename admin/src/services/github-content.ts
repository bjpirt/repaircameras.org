import { parseItemPage, serializeItemPage } from "@shared/itemPage";
import {
  parseManufacturerPage,
  serializeManufacturerPage,
  type ManufacturerPage,
} from "@shared/manufacturerPage";
import { itemPath, manufacturerDir, manufacturerPath, type Section } from "@shared/sections";
import type { ItemPage } from "@shared/types/itemPage";
import {
  fetchTextFile,
  listDirectory,
  upstreamSource,
  type ContentSource,
  type FileChange,
} from "./github";

// Reads and writes manufacturer and item (camera or lens) pages. Functions
// here only work out which files change; the draft commits them.

const LINKS_PATH = "site/_data/links";
const FILES_PATH = "site/files";

export interface NewLinkEntry {
  id: string;
  title: string;
  url: string;
  description: string;
  thumbnailBlob: Blob;
}

export async function pathExists(
  token: string,
  source: ContentSource,
  path: string,
): Promise<boolean> {
  return (await fetchTextFile(token, path, source)) !== null;
}

// --- Item pages ---

export interface ItemRef {
  section: Section;
  manufacturerSlug: string;
  slug: string;
}

export async function fetchItemPage(
  token: string,
  source: ContentSource,
  { section, manufacturerSlug, slug }: ItemRef,
): Promise<ItemPage> {
  const path = itemPath(section, manufacturerSlug, slug);
  const file = await fetchTextFile(token, path, source);
  if (!file) throw new Error(`There's no page at ${path}`);
  return parseItemPage(file.text);
}

export interface ItemChanges {
  item: ItemRef;
  page: ItemPage;
  newLinks: NewLinkEntry[];
  // Set when the page is for a manufacturer that doesn't exist yet
  newManufacturer?: ManufacturerPage;
}

// Every file an item page save writes
export function itemPageChanges({ item, page, newLinks, newManufacturer }: ItemChanges): FileChange[] {
  const { section, manufacturerSlug, slug } = item;
  const changes: FileChange[] = [
    { path: itemPath(section, manufacturerSlug, slug), text: serializeItemPage(page, section) },
  ];

  if (newManufacturer) {
    changes.push(...manufacturerPageChanges(section, manufacturerSlug, newManufacturer));
  }

  for (const link of newLinks) {
    const { title, url, description } = link;
    changes.push(
      {
        path: `${LINKS_PATH}/${link.id}.json`,
        text: JSON.stringify({ title, url, description }, null, 2) + "\n",
      },
      { path: `${LINKS_PATH}/${link.id}.jpg`, binary: link.thumbnailBlob },
    );
  }

  return changes;
}

// --- Manufacturer pages ---

export async function fetchManufacturerPage(
  token: string,
  source: ContentSource,
  section: Section,
  slug: string,
): Promise<ManufacturerPage> {
  const path = manufacturerPath(section, slug);
  const file = await fetchTextFile(token, path, source);
  if (!file) throw new Error(`There's no manufacturer page at ${path}`);
  return parseManufacturerPage(file.text);
}

export const manufacturerPageChanges = (
  section: Section,
  slug: string,
  page: ManufacturerPage,
): FileChange[] => [
  { path: manufacturerPath(section, slug), text: serializeManufacturerPage(page, section) },
];

export interface ItemFile {
  path: string;
  markdown: string;
}

// Item pages are grouped under a manufacturer by the name in their
// frontmatter, so renaming a manufacturer rewrites each of its items
export function renamedItemChanges(
  items: ItemFile[],
  section: Section,
  newName: string,
): FileChange[] {
  return items.flatMap(({ path, markdown }) => {
    const page = parseItemPage(markdown);
    if (page.manufacturer === newName) return [];
    return [{ path, text: serializeItemPage({ ...page, manufacturer: newName }, section) }];
  });
}

// The manufacturer's own page, plus its items when the name changes
export async function manufacturerSaveChanges(
  token: string,
  source: ContentSource,
  section: Section,
  slug: string,
  page: ManufacturerPage,
  previousName: string | null,
): Promise<FileChange[]> {
  const changes = manufacturerPageChanges(section, slug, page);
  if (previousName === null || previousName === page.name) return changes;

  const entries = await listDirectory(token, manufacturerDir(section, slug), source);
  const itemFiles = await Promise.all(
    entries
      .filter((entry) => entry.type === "file" && entry.name.endsWith(".md") && entry.name !== "index.md")
      .map(async ({ path }): Promise<ItemFile> => {
        const file = await fetchTextFile(token, path, source);
        if (!file) throw new Error(`${path} disappeared while renaming`);
        return { path, markdown: file.text };
      }),
  );

  return [...changes, ...renamedItemChanges(itemFiles, section, page.name)];
}

// --- Local PDFs (removed once the last one moves to the Internet Archive) ---

export async function listPdfFiles(token: string): Promise<string[]> {
  const items = await listDirectory(token, FILES_PATH, upstreamSource());
  return items
    .filter((item) => item.type === "file" && item.name.endsWith(".pdf"))
    .map((item) => item.name.replace(/\.pdf$/, ""));
}
