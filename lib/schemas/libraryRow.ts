import { z } from "zod";

// One row of importer/library.json, as the site reads it. The importer works
// every value out and stores it; the site only reads them (see importer/CLAUDE.md).
// Every column is a string; only the ones the site uses are listed.
export const LibraryRowSchema = z.looseObject({
  FileID: z.string().min(1),
  State: z.string(),
  // The archive.org item, e.g. "repaircameras-pentax-mx-service-manual"
  ArchiveId: z.string(),
  // processed-files/<type>/<make>/<file>.pdf: the file is the PDF's name in the item
  OutputPath: z.string(),
  Title: z.string(),
  Description: z.string(),
  // Bytes of the PDF in the item
  ArchiveSize: z.string().regex(/^\d*$/, "ArchiveSize must be a number of bytes"),
  Series: z.string(),
  // Set only for an issue of a periodical: "1972-05" (or "1975") and "May-June"
  IssueMonth: z.string(),
  IssueLabel: z.string(),
  // Product ids, the headline first: "nikon/md-3, nikon/f2"
  Products: z.string().default(""),
});

export type LibraryRow = z.infer<typeof LibraryRowSchema>;

// The states of a row the site shows: on the Internet Archive and linked
export const PUBLISHED_STATES = ["processed", "corrected"];
