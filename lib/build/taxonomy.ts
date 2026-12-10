// Build-time only (Node): reads and checks the shared vocabularies in taxonomy/,
// and the series, whose records are in data/series. The makes are records too
// (data/makes), read with the others by lib/build/records.ts
import fs from "fs";
import Path from "path";
import { fileURLToPath } from "url";
import { z } from "zod";
import { parseEntry } from "../schemas/parseEntry.ts";
import { MakeRecordSchema, SeriesRecordSchema } from "../schemas/records.ts";
import { TAXONOMY_FILES, taxonomyProblems, type Taxonomy } from "../schemas/taxonomy.ts";
import { readSeriesRecords, seriesVocabulary } from "./records.ts";

export const TAXONOMY_DIR = "taxonomy";
// Found from this file, so tests that read a copy of taxonomy/ still find the records
export const SERIES_DIR = Path.resolve(Path.dirname(fileURLToPath(import.meta.url)), "../../data/series");

// Reads every taxonomy file and the series records, failing with the file and
// the problem if one is invalid or they disagree with each other
export async function readTaxonomy(dir: string = TAXONOMY_DIR, seriesDir: string = SERIES_DIR): Promise<Taxonomy> {
  const entries = await Promise.all(
    Object.entries(TAXONOMY_FILES).map(async ([name, schema]) => {
      const path = Path.join(dir, `${name}.json`);
      const raw = JSON.parse(await fs.promises.readFile(path, "utf8"));
      return [name, parseEntry(schema, path, raw)];
    }),
  );
  const taxonomy = {
    ...Object.fromEntries(entries),
    series: seriesVocabulary(readSeriesRecords(seriesDir)),
  } as Taxonomy;

  const problems = taxonomyProblems(taxonomy);
  if (problems.length > 0) {
    throw new Error(`${dir} is inconsistent: ${problems.join("; ")}`);
  }
  return taxonomy;
}

// The schemas the importer (Python) checks the same files against, as JSON
// Schema, as written to taxonomy/schemas/: one per taxonomy file, and
// make.schema.json and series.schema.json for a make or series record's frontmatter
export function taxonomyJsonSchemas(): Record<string, string> {
  const schemas: Record<string, z.ZodType> = { ...TAXONOMY_FILES, make: MakeRecordSchema, series: SeriesRecordSchema };
  return Object.fromEntries(
    Object.entries(schemas).map(([name, schema]) => [
      `${name}.schema.json`,
      JSON.stringify(z.toJSONSchema(schema, { io: "input" }), null, 2) + "\n",
    ]),
  );
}
