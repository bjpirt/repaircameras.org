import { LinkEntrySchema, serializeLinkEntry, type LinkEntry } from "@shared/schemas/link";
import {
  PublicationEntrySchema,
  serializePublicationEntry,
  type PublicationEntry,
} from "@shared/schemas/publication";
import { parseEntry } from "@shared/schemas/parseEntry";
import {
  makePath,
  parseMakeFile,
  parseProductFile,
  productPath,
  serializeMakeFile,
  serializeProductFile,
  type MakeFile,
  type ProductFile,
} from "@shared/recordFiles";
import { fetchTextFile, type ContentSource, type FileChange } from "./github";

// Reads and writes make and product records, links and publications. Functions
// here only work out which files change; the draft commits them. Documents
// (Internet Archive files) belong to the importer: the admin only shows them.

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
