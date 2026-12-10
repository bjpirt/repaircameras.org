import { LinkEntrySchema, serializeLinkEntry, type LinkEntry } from "@shared/schemas/link";
import { parseEntry } from "@shared/schemas/parseEntry";
import {
  makePath,
  parseMakeFile,
  parseProductFile,
  parseSeriesFile,
  productPath,
  serializeMakeFile,
  serializeProductFile,
  serializeSeriesFile,
  seriesPath,
  type MakeFile,
  type ProductFile,
  type SeriesFile,
} from "@shared/recordFiles";
import { fetchTextFile, type ContentSource, type FileChange } from "./github";

// Reads and writes make, product and series records, and links. Functions
// here only work out which files change; the draft commits them. Documents
// (Internet Archive files) belong to the importer: the admin only shows them.

const LINKS_PATH = "site/_data/links";

export interface NewLinkEntry {
  id: string;
  title: string;
  url: string;
  description: string;
  thumbnailBlob: Blob;
}

// --- Make and product records ---

export async function fetchMakeRecord(token: string, source: ContentSource, id: string): Promise<MakeFile> {
  const path = makePath(id);
  const file = await fetchTextFile(token, path, source);
  if (!file) throw new Error(`There's no make at ${path}`);
  return parseMakeFile(path, file.text);
}

export const makeRecordChanges = (id: string, make: MakeFile): FileChange[] => [
  { path: makePath(id), text: serializeMakeFile(make) },
];

export async function fetchProductRecord(token: string, source: ContentSource, id: string): Promise<ProductFile> {
  const path = productPath(id);
  const file = await fetchTextFile(token, path, source);
  if (!file) throw new Error(`There's no product at ${path}`);
  return parseProductFile(path, file.text);
}

// The product's record, plus any links created with it
export const productRecordChanges = (id: string, product: ProductFile, newLinks: NewLinkEntry[]): FileChange[] => [
  { path: productPath(id), text: serializeProductFile(product) },
  ...newLinks.flatMap(({ id: linkId, title, url, description, thumbnailBlob }) =>
    linkEntryChanges(linkId, { title, url, description }, thumbnailBlob),
  ),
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

// --- Publications: the periodical series (data/series/{id}.md) ---

export async function fetchSeriesRecord(token: string, source: ContentSource, id: string): Promise<SeriesFile> {
  const path = seriesPath(id);
  const file = await fetchTextFile(token, path, source);
  if (!file) throw new Error(`There's no series at ${path}`);
  return parseSeriesFile(path, file.text);
}

export const seriesRecordChanges = (id: string, series: SeriesFile): FileChange[] => [
  { path: seriesPath(id), text: serializeSeriesFile(series) },
];
