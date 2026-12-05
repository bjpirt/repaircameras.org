import { parseItemPage, serializeItemPage } from "@shared/itemPage";
import {
  parseManufacturerPage,
  serializeManufacturerPage,
  type ManufacturerPage,
} from "@shared/manufacturerPage";
import { IaEntrySchema, serializeIaEntry, type IaEntry } from "@shared/schemas/iaEntry";
import { LinkEntrySchema, serializeLinkEntry, type LinkEntry } from "@shared/schemas/link";
import {
  PublicationEntrySchema,
  serializePublicationEntry,
  type PublicationEntry,
} from "@shared/schemas/publication";
import { parseEntry } from "@shared/schemas/parseEntry";
import { itemPath, manufacturerDir, manufacturerPath, type Section } from "@shared/sections";
import type { ItemPage } from "@shared/types/itemPage";
import { fetchTextFile, listDirectory, type ContentSource, type FileChange } from "./github";

// Reads and writes manufacturer and item (camera or lens) pages, Internet
// Archive file entries and links. Functions here only work out which files
// change; the draft commits them.

const IA_PATH = "site/_data/ia";
const LINKS_PATH = "site/_data/links";
const PUBLICATIONS_PATH = "site/_data/publications";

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

// A file entry created alongside a page, with an optional thumbnail
export interface NewFileEntry {
  id: string;
  entry: IaEntry;
  thumbnail: Blob | null;
}

export interface ItemChanges {
  item: ItemRef;
  page: ItemPage;
  newLinks: NewLinkEntry[];
  newFiles?: NewFileEntry[];
  // Set when the page is for a manufacturer that doesn't exist yet
  newManufacturer?: ManufacturerPage;
}

// Every file an item page save writes
export function itemPageChanges({
  item,
  page,
  newLinks,
  newFiles = [],
  newManufacturer,
}: ItemChanges): FileChange[] {
  const { section, manufacturerSlug, slug } = item;
  return [
    { path: itemPath(section, manufacturerSlug, slug), text: serializeItemPage(page, section) },
    ...(newManufacturer ? manufacturerPageChanges(section, manufacturerSlug, newManufacturer) : []),
    ...newFiles.flatMap(({ id, entry, thumbnail }) => iaEntryChanges(id, entry, thumbnail)),
    ...newLinks.flatMap(({ id, title, url, description, thumbnailBlob }) =>
      linkEntryChanges(id, { title, url, description }, thumbnailBlob),
    ),
  ];
}

// Attaches a file to some pages and removes it from others
export async function fileUsageChanges(
  token: string,
  source: ContentSource,
  fileId: string,
  { attach, detach }: { attach: ItemRef[]; detach: ItemRef[] },
): Promise<FileChange[]> {
  const update = async (item: ItemRef, relink: (ids: string[]) => string[]): Promise<FileChange> => {
    const page = await fetchItemPage(token, source, item);
    return {
      path: itemPath(item.section, item.manufacturerSlug, item.slug),
      text: serializeItemPage({ ...page, relatedArchives: relink(page.relatedArchives) }, item.section),
    };
  };

  return Promise.all([
    ...attach.map((item) => update(item, (ids) => (ids.includes(fileId) ? ids : [...ids, fileId]))),
    ...detach.map((item) => update(item, (ids) => ids.filter((id) => id !== fileId))),
  ]);
}

// --- Internet Archive file entries ---

const iaEntryPath = (id: string) => `${IA_PATH}/${id}.json`;

export async function fetchIaEntry(token: string, source: ContentSource, id: string): Promise<IaEntry> {
  const path = iaEntryPath(id);
  const file = await fetchTextFile(token, path, source);
  if (!file) throw new Error(`There's no file entry at ${path}`);
  // Entries waiting for their upload are valid here: the editor is where
  // they get finished
  return parseEntry(IaEntrySchema, path, JSON.parse(file.text));
}

export const iaEntryChanges = (id: string, entry: IaEntry, thumbnail: Blob | null): FileChange[] => [
  { path: iaEntryPath(id), text: serializeIaEntry(entry) },
  ...(thumbnail ? [{ path: `${IA_PATH}/${id}.jpg`, binary: thumbnail }] : []),
];

// --- Links ---

const linkEntryPath = (id: string) => `${LINKS_PATH}/${id}.json`;

export async function fetchLinkEntry(token: string, source: ContentSource, id: string): Promise<LinkEntry> {
  const path = linkEntryPath(id);
  const file = await fetchTextFile(token, path, source);
  if (!file) throw new Error(`There's no link at ${path}`);
  return parseEntry(LinkEntrySchema, path, JSON.parse(file.text));
}

export const linkEntryChanges = (id: string, entry: LinkEntry, thumbnail: Blob | null): FileChange[] => [
  { path: linkEntryPath(id), text: serializeLinkEntry(entry) },
  ...(thumbnail ? [{ path: `${LINKS_PATH}/${id}.jpg`, binary: thumbnail }] : []),
];

// --- Publications ---

export const publicationEntryPath = (id: string) => `${PUBLICATIONS_PATH}/${id}.json`;

export async function fetchPublicationEntry(
  token: string,
  source: ContentSource,
  id: string,
): Promise<PublicationEntry> {
  const path = publicationEntryPath(id);
  const file = await fetchTextFile(token, path, source);
  if (!file) throw new Error(`There's no publication at ${path}`);
  return parseEntry(PublicationEntrySchema, path, JSON.parse(file.text));
}

export const publicationEntryChanges = (id: string, entry: PublicationEntry): FileChange[] => [
  { path: publicationEntryPath(id), text: serializePublicationEntry(entry) },
];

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
