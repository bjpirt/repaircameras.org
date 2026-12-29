// Build-time only (Node): reads and checks the make, product and series records
// in data/, the source of the site's make, product and series pages
import fs from "fs";
import Path from "path";
import { parseFrontmatter } from "../frontmatter.ts";
import { specProblems } from "../productSpecs.ts";
import { parseEntry } from "../schemas/parseEntry.ts";
import {
  MakeRecordSchema,
  ProductRecordSchema,
  SeriesRecordSchema,
  type Make,
  type MakeRecord,
  type Product,
  type ProductRecord,
  type Records,
  type Series,
  type SeriesRecord,
} from "../schemas/records.ts";
import type { Series as SeriesEntry, Taxonomy } from "../schemas/taxonomy.ts";

export const RECORDS_DIR = "data";

export type { Make, Product, Records, Series };


// Every .md file under dir, as ids relative to it ("nikon/f2"), sorted
function markdownIds(dir: string): string[] {
  if (!fs.existsSync(dir)) return [];
  return (fs.readdirSync(dir, { recursive: true }) as string[])
    .filter((name) => name.endsWith(".md"))
    .map((name) => name.slice(0, -3).split(Path.sep).join("/"))
    .sort();
}

function readFolder<T>(dir: string, schema: Parameters<typeof parseEntry>[0]) {
  return markdownIds(dir).map((id) => {
    const path = Path.join(dir, `${id}.md`);
    const { attributes, body } = parseFrontmatter(fs.readFileSync(path, "utf8"));
    return { id, body, ...(parseEntry(schema, path, attributes) as T) };
  });
}

// Reads every record, failing with the file and the problem if one is invalid,
// names a make or product type that doesn't exist, has a style, film or mount its
// product type can't have, or gives a make a name or alias
// another make has (whatever its case), since the importer identifies makes by them
export function readRecords(dir: string, taxonomy: Taxonomy): Records {
  const makes = Object.fromEntries(
    readFolder<MakeRecord>(Path.join(dir, "makes"), MakeRecordSchema).map((m) => [m.id, m]),
  );
  const names = new Map<string, string>();
  for (const make of Object.values(makes)) {
    for (const name of [make.name, ...make.aliases]) {
      const other = names.get(name.toLowerCase());
      if (other !== undefined && other !== make.id) {
        throw new Error(`${Path.join(dir, "makes", `${make.id}.md`)}: ${name} is also make ${other}'s name or alias`);
      }
      names.set(name.toLowerCase(), make.id);
    }
  }
  const productTypes = new Set(taxonomy["product-types"].map((t) => t.slug));
  const products: Record<string, Product> = {};
  for (const p of readFolder<ProductRecord>(Path.join(dir, "products"), ProductRecordSchema)) {
    const path = Path.join(dir, "products", `${p.id}.md`);
    const [make, ...rest] = p.id.split("/");
    if (rest.length !== 1) throw new Error(`${path}: a product is data/products/<make>/<model>.md`);
    if (!makes[make]) throw new Error(`${path}: there's no make record data/makes/${make}.md`);
    if (!productTypes.has(p.productType)) {
      throw new Error(`${path}: productType ${p.productType} isn't in taxonomy/product-types.json`);
    }
    const problems = specProblems(p, taxonomy);
    if (problems.length > 0) throw new Error(`${path}: ${problems.join("; ")}`);
    products[p.id] = { ...p, make };
  }
  const series = Object.fromEntries(readSeriesRecords(Path.join(dir, "series")).map((s) => [s.id, s]));
  return { makes, products, series };
}

// The series records alone (data/series), by id
export const readSeriesRecords = (dir: string = Path.join(RECORDS_DIR, "series")): Series[] =>
  readFolder<SeriesRecord>(dir, SeriesRecordSchema);

// The series as the shared vocabulary lists them: each record's frontmatter and
// its slug, without what only its page uses (the cover and description)
export const seriesVocabulary = (records: Series[]): SeriesEntry[] =>
  records.map(({ id, body: _body, cover: _cover, ...fields }) => ({ slug: id, ...fields }) as SeriesEntry);
