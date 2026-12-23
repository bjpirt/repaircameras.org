import { z } from "zod";
import { parseEntry } from "./parseEntry";

// A file hosted on the Internet Archive, as stored in site/_data/ia/{id}.json.
// The metadata is snapshotted from the archive.org record so builds stay
// offline.
export const IaEntrySchema = z.object({
  // archive.org item identifier, e.g. "repaircameras-pentax-mx-service-manual"
  identifier: z.string(),
  // The PDF's name within the item
  file: z.string(),
  title: z.string().min(1, "Title is required"),
  description: z.string().optional(),
  author: z.string().min(1).optional(),
  pages: z.number().int().positive().optional(),
  size: z.number().int().positive().optional(),
  // Set when the file is an issue of a publication (see lib/publications.ts)
  publication: z.string().min(1).optional(),
  // "YYYY-MM" places the issue in its run; "YYYY" when the month is unknown
  date: z
    .string()
    .regex(/^\d{4}(-\d{2})?$/, "Date must be YYYY or YYYY-MM")
    .optional(),
  // Label for the issue within its year, e.g. "May-June"
  issue: z.string().optional(),
});

export type IaEntry = z.infer<typeof IaEntrySchema>;

// A contributor can submit a file that isn't on the Internet Archive yet by
// sharing a public link. The entry is created with everything except where
// the file lives, and the maintainer fills that in once they've uploaded it.
export const isPendingUpload = (entry: Pick<IaEntry, "identifier" | "file">) =>
  entry.identifier.trim() === "" || entry.file.trim() === "";

// Validates one site/_data/ia/{id}.json. Throws on invalid data, and on
// entries still waiting for their upload, so neither can reach the live site.
export function parseIaEntry(id: string, raw: unknown): IaEntry {
  const path = `site/_data/ia/${id}.json`;
  const entry = parseEntry(IaEntrySchema, path, raw);

  if (isPendingUpload(entry)) {
    throw new Error(
      `${path} is waiting for its Internet Archive upload. Upload the file ` +
        `from the link in the pull request, then fill in "identifier" and "file".`,
    );
  }

  return entry;
}

// Writes an entry as site/_data/ia/{id}.json, in the field order the existing
// files use. Unset optional fields are left out.
export function serializeIaEntry(entry: IaEntry): string {
  const { identifier, file, title, description, author, pages, size, publication, date, issue } = entry;
  return (
    JSON.stringify({ identifier, file, title, description, author, pages, size, publication, date, issue }, null, 2) + "\n"
  );
}
