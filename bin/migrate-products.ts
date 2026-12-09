// Phase 3's migration (lib/migration/migrate.ts), as a dry run:
//
//   npx tsx bin/migrate-products.ts --out <dir>
//
// Reads the camera and lens pages, make indexes, taxonomy, publications,
// importer/library.json and the IA descriptors, and writes to <dir>:
//   data/makes, data/products, data/series  the records
//   redirects.json                          every moved URL
//   document-products.json                  FileID → Products, for the importer
//   migration-report.md / .json             what needs a look before cutover
// Nothing in the repo changes.
import fs from "fs";
import Path from "path";
import { parseArgs } from "util";
import { stringifyFrontmatter, parseFrontmatter } from "../lib/frontmatter.ts";
import { parseItemPage } from "../lib/itemPage.ts";
import { readJsonEntries } from "../lib/build/readEntries.ts";
import { readTaxonomy } from "../lib/build/taxonomy.ts";
import { PublicationEntrySchema } from "../lib/schemas/publication.ts";
import { parseEntry } from "../lib/schemas/parseEntry.ts";
import { MakeRecordSchema, ProductRecordSchema, SeriesRecordSchema } from "../lib/schemas/records.ts";
import { migrate, type OldSection, type SourceMakeIndex, type SourcePage } from "../lib/migration/migrate.ts";
import { renderReport } from "../lib/migration/report.ts";
import type { z } from "zod";

const { values } = parseArgs({ options: { out: { type: "string" } } });
if (!values.out) {
  console.error("Usage: npx tsx bin/migrate-products.ts --out <dir>");
  process.exit(1);
}
const out = Path.resolve(values.out);

const SECTIONS: OldSection[] = ["cameras", "lenses"];
const pages: SourcePage[] = [];
const makeIndexes: SourceMakeIndex[] = [];
for (const section of SECTIONS) {
  const dir = `site/${section}`;
  for (const make of fs.readdirSync(dir).filter((m) => fs.statSync(`${dir}/${m}`).isDirectory())) {
    for (const file of fs.readdirSync(`${dir}/${make}`).filter((f) => f.endsWith(".md"))) {
      const text = fs.readFileSync(`${dir}/${make}/${file}`, "utf8");
      if (file === "index.md") {
        makeIndexes.push({ section, make, name: String(parseFrontmatter(text).attributes.manufacturer) });
      } else {
        pages.push({ section, make, slug: file.replace(/\.md$/, ""), page: parseItemPage(text) });
      }
    }
  }
}

const taxonomy = await readTaxonomy();
const publications = Object.fromEntries(
  (await readJsonEntries("site/_data/publications")).map(({ id, path, raw }) => [
    id,
    parseEntry(PublicationEntrySchema, path, raw),
  ]),
);
const rows = JSON.parse(fs.readFileSync("importer/library.json", "utf8"));
const descriptors = fs
  .readdirSync("site/_data/ia")
  .filter((f) => f.endsWith(".json"))
  .map((f) => f.replace(/\.json$/, ""));
const redirects = JSON.parse(fs.readFileSync("site/_data/redirects.json", "utf8"));

const result = migrate({ pages, makeIndexes, taxonomy, publications, rows, descriptors, redirects });

// Every record must pass its own schema before anything is written
const writeRecords = <S extends z.ZodType>(
  schema: S,
  dir: string,
  records: Record<string, { record: unknown; body: string }>,
) => {
  for (const [id, { record, body }] of Object.entries(records)) {
    const path = Path.join(out, dir, `${id}.md`);
    parseEntry(schema, path, record);
    fs.mkdirSync(Path.dirname(path), { recursive: true });
    fs.writeFileSync(path, stringifyFrontmatter(record as Record<string, unknown>, body));
  }
};

fs.rmSync(Path.join(out, "data"), { recursive: true, force: true });
writeRecords(MakeRecordSchema, "data/makes", result.makes);
writeRecords(ProductRecordSchema, "data/products", result.products);
writeRecords(SeriesRecordSchema, "data/series", result.series);
const writeJson = (name: string, value: unknown) =>
  fs.writeFileSync(Path.join(out, name), JSON.stringify(value, null, 2) + "\n");
writeJson("redirects.json", result.redirects);
writeJson("document-products.json", result.documentProducts);
writeJson("migration-report.json", result.report);
fs.writeFileSync(Path.join(out, "migration-report.md"), renderReport(result));

console.log(`Wrote ${Object.keys(result.products).length} products, ${Object.keys(result.makes).length} makes, ` +
  `${Object.keys(result.series).length} series and ${result.redirects.length} redirects to ${out}`);
console.log(`Report: ${Path.join(out, "migration-report.md")}`);
