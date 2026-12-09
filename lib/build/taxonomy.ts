// Build-time only (Node): reads and checks the shared vocabularies in taxonomy/
import fs from "fs";
import Path from "path";
import { z } from "zod";
import { parseEntry } from "../schemas/parseEntry.ts";
import { TAXONOMY_FILES, taxonomyProblems, type Taxonomy } from "../schemas/taxonomy.ts";

export const TAXONOMY_DIR = "taxonomy";

// Reads every taxonomy file, failing with the file and the problem if one is
// invalid or the files disagree with each other
export async function readTaxonomy(dir: string = TAXONOMY_DIR): Promise<Taxonomy> {
  const entries = await Promise.all(
    Object.entries(TAXONOMY_FILES).map(async ([name, schema]) => {
      const path = Path.join(dir, `${name}.json`);
      const raw = JSON.parse(await fs.promises.readFile(path, "utf8"));
      return [name, parseEntry(schema, path, raw)];
    }),
  );
  const taxonomy = Object.fromEntries(entries) as Taxonomy;

  const problems = taxonomyProblems(taxonomy);
  if (problems.length > 0) {
    throw new Error(`${dir} is inconsistent: ${problems.join("; ")}`);
  }
  return taxonomy;
}

// Each taxonomy file's schema as JSON Schema, as written to taxonomy/schemas/
export function taxonomyJsonSchemas(): Record<string, string> {
  return Object.fromEntries(
    Object.entries(TAXONOMY_FILES).map(([name, schema]) => [
      `${name}.schema.json`,
      JSON.stringify(z.toJSONSchema(schema, { io: "input" }), null, 2) + "\n",
    ]),
  );
}
