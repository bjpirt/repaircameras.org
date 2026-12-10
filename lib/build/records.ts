// Build-time only (Node): reads and checks the make, product and series records
// in data/, the source of the site's make, product and series pages
import fs from "fs";
import Path from "path";
import { parseFrontmatter } from "../frontmatter.ts";
import { parseEntry } from "../schemas/parseEntry.ts";
import {
  MakeRecordSchema,
  ProductRecordSchema,
  SeriesRecordSchema,
  type MakeRecord,
  type ProductRecord,
  type SeriesRecord,
} from "../schemas/records.ts";
import type { Taxonomy } from "../schemas/taxonomy.ts";

export const RECORDS_DIR = "data";

// Each record with its id (its path under its folder, without .md) and its body,
// the page's description text
export type WithId<T> = T & { id: string; body: string };
export type Make = WithId<MakeRecord>;
export type Product = WithId<ProductRecord> & { make: string };
export type Series = WithId<SeriesRecord>;

export type Records = {
  makes: Record<string, Make>;
  products: Record<string, Product>;
  series: Record<string, Series>;
};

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

// Reads every record, failing with the file and the problem if one is invalid or
// names a make or product type that doesn't exist
export function readRecords(dir: string, taxonomy: Taxonomy): Records {
  const makes = Object.fromEntries(
    readFolder<MakeRecord>(Path.join(dir, "makes"), MakeRecordSchema).map((m) => [m.id, m]),
  );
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
    products[p.id] = { ...p, make };
  }
  const series = Object.fromEntries(
    readFolder<SeriesRecord>(Path.join(dir, "series"), SeriesRecordSchema).map((s) => [s.id, s]),
  );
  return { makes, products, series };
}
