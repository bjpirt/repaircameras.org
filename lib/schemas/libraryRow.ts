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
  // Who wrote it: a person ("Rick Oleson"), the maker for a manufacturer's manual,
  // the series for a periodical; blank when unknown
  Author: z.string().default(""),
  // How many pages the PDF has; blank when unknown
  Pages: z.string().regex(/^\d*$/, "Pages must be a number").default(""),
  // Bytes of the PDF in the item
  ArchiveSize: z.string().regex(/^\d*$/, "ArchiveSize must be a number of bytes"),
  // What kind of document it is: a slug from taxonomy/doc-types.json
  DocType: z.string().default(""),
  Series: z.string(),
  // Set only for an issue of a periodical: "1972-05" (or "1975") and "May-June"
  IssueMonth: z.string(),
  IssueLabel: z.string(),
  // Ids of the products it covers, the headline first: "nikon/f2, nikon/f2as"
  Products: z.string().default(""),
  // Ids of the products it's useful for but doesn't cover: a motor drive's bodies
  RelatedProducts: z.string().default(""),
});

export type LibraryRow = z.infer<typeof LibraryRowSchema>;

// The states of a row the site shows: on the Internet Archive and linked
export const PUBLISHED_STATES = ["processed", "corrected"];
