import type { IaEntry } from "@shared/schemas/iaEntry";

// Looks up files contributors have already put on the Internet Archive.
// archive.org's metadata API allows cross-origin requests, so this runs in the
// browser. Its thumbnail images don't, so contributors add a thumbnail
// themselves.

const METADATA_BASE = "https://archive.org/metadata";

// Items uploaded for this site carry this prefix, which site ids drop
// (repaircameras-pentax-mx-service-manual → pentax-mx-service-manual)
const SITE_PREFIX = "repaircameras-";

// Identifiers are letters, digits, dots, hyphens and underscores
const IDENTIFIER = /^[A-Za-z0-9._-]+$/;

// The item identifier from anything a contributor might paste: a details,
// download or embed link, or the bare identifier
export function parseArchiveIdentifier(input: string): string | null {
  const value = input.trim();
  if (!value) return null;
  if (IDENTIFIER.test(value)) return value;

  let url: URL;
  try {
    url = new URL(value);
  } catch {
    return null;
  }
  if (!/(^|\.)archive\.org$/.test(url.hostname)) return null;

  const [section, identifier] = url.pathname.split("/").filter(Boolean);
  if (!["details", "download", "embed"].includes(section)) return null;
  return identifier && IDENTIFIER.test(identifier) ? identifier : null;
}

// The id to give the item's entry in site/_data/ia
export const siteIdForIdentifier = (identifier: string): string =>
  (identifier.startsWith(SITE_PREFIX) ? identifier.slice(SITE_PREFIX.length) : identifier).toLowerCase();

interface ArchiveMetadata {
  metadata?: {
    title?: string | string[];
    description?: string | string[];
  };
  files?: Array<{ name: string; source?: string; size?: string | number }>;
}

const firstValue = (value: string | string[] | undefined): string =>
  (Array.isArray(value) ? value[0] : value) ?? "";

// archive.org descriptions can contain HTML; the site shows plain text
export function toPlainText(html: string): string {
  const doc = new DOMParser().parseFromString(html, "text/html");
  return (doc.body.textContent ?? "").replace(/\s+/g, " ").trim();
}

export function entryFromMetadata(identifier: string, response: ArchiveMetadata): IaEntry {
  if (!response.metadata) {
    throw new Error(`There's no Internet Archive item called "${identifier}"`);
  }

  // The uploaded PDF, rather than one archive.org derived from another format
  const pdfs = (response.files ?? []).filter((f) => f.name.toLowerCase().endsWith(".pdf"));
  const pdf = pdfs.find((f) => f.source === "original") ?? pdfs[0];
  if (!pdf) throw new Error(`The Internet Archive item "${identifier}" has no PDF`);

  const size = Number(pdf.size);
  return {
    identifier,
    file: pdf.name,
    title: firstValue(response.metadata.title).trim() || identifier,
    description: toPlainText(firstValue(response.metadata.description)) || undefined,
    size: Number.isInteger(size) && size > 0 ? size : undefined,
  };
}

export async function lookUpArchiveItem(identifier: string): Promise<IaEntry> {
  const res = await fetch(`${METADATA_BASE}/${encodeURIComponent(identifier)}`);
  if (!res.ok) throw new Error(`Couldn't reach the Internet Archive (${res.status})`);
  return entryFromMetadata(identifier, await res.json());
}
