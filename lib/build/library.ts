// Build-time only (Node): reads importer/library.json, checking each row the site
// reads against LibraryRowSchema
import fs from "fs";
import { z } from "zod";
import { parseEntry } from "../schemas/parseEntry.ts";
import { LibraryRowSchema, type LibraryRow } from "../schemas/libraryRow.ts";

export const LIBRARY_PATH = "importer/library.json";

export function readLibrary(path: string = LIBRARY_PATH): LibraryRow[] {
  const raw = JSON.parse(fs.readFileSync(path, "utf8"));
  return parseEntry(z.array(LibraryRowSchema), path, raw);
}
