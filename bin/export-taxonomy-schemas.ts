// Writes the Zod schemas for taxonomy/*.json out as JSON Schema, for the
// importer (Python) to validate the same files against. Run it after changing
// lib/schemas/taxonomy.ts:
//
//   npx tsx bin/export-taxonomy-schemas.ts
//
// A test fails while the written files are out of date.
import fs from "fs";
import Path from "path";
import { TAXONOMY_DIR, taxonomyJsonSchemas } from "../lib/build/taxonomy.ts";

const dir = Path.join(TAXONOMY_DIR, "schemas");
fs.mkdirSync(dir, { recursive: true });
for (const [name, contents] of Object.entries(taxonomyJsonSchemas())) {
  fs.writeFileSync(Path.join(dir, name), contents);
  console.log(`Wrote ${Path.join(dir, name)}`);
}
