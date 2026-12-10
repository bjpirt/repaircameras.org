import { z } from "zod";
import { SeriesSchema } from "./taxonomy";

// The records the site's make, product and series pages are generated from:
// markdown files whose frontmatter is checked here and whose body is the page's
// description. Each record's id is its path.

const slug = z
  .string()
  .regex(/^[a-z0-9]+(-[a-z0-9]+)*$/, "Must be a lowercase kebab-case slug");

// data/makes/{make}.md — the one list of makes
export const MakeRecordSchema = z.strictObject({
  name: z.string().min(1, "Name is required"),
  aliases: z
    .array(z.string().min(1))
    .default([])
    .describe("Other names in filenames and documents that mean this make (Fujica means Fuji)"),
});

// A known fault on a product page, with its cause and fix
export const TroubleshootingEntrySchema = z.object({
  symptom: z.string().min(1, "Symptom is required"),
  cause: z.string().min(1, "Cause is required"),
  solution: z.string().min(1, "Solution is required"),
});
export type TroubleshootingEntry = z.infer<typeof TroubleshootingEntrySchema>;

// data/products/{make}/{model}.md — one product, of one product type. Its id is
// "{make}/{model}", and its make's name comes from the make record.
export const ProductRecordSchema = z.strictObject({
  // YAML reads purely numeric models (e.g. `model: 139`) as numbers
  model: z
    .union([z.string(), z.number()])
    .transform(String)
    .pipe(z.string().min(1, "Model is required")),
  productType: slug.describe("A product type from taxonomy/product-types.json"),
  aliases: z
    .array(z.string().min(1))
    .default([])
    .describe("Other names the model was sold under (the Nikon F55 is the N55 in the US)"),
  relatedLinks: z.array(z.string().min(1)).default([]).describe("Ids of site/_data/links entries"),
  troubleshooting: z.array(TroubleshootingEntrySchema).default([]),
});

// data/series/{slug}.md — a periodical or course: the vocabulary the importer
// uses (taxonomy.series, read from these records) plus what its page shows
const cover = z
  .string()
  .min(1)
  .optional()
  .describe("Id of the issue whose thumbnail represents it; defaults to the first issue");

export const SeriesRecordSchema = z.discriminatedUnion("kind", [
  SeriesSchema.options[0].omit({ slug: true }).extend({ cover }),
  SeriesSchema.options[1].omit({ slug: true }).extend({ cover }),
]);

export type MakeRecord = z.infer<typeof MakeRecordSchema>;
export type ProductRecord = z.infer<typeof ProductRecordSchema>;
export type SeriesRecord = z.infer<typeof SeriesRecordSchema>;

// A record as read: its id (its path under its folder, without .md) and its
// body, the page's description text. A product also knows its make's id.
export type WithId<T> = T & { id: string; body: string };
export type Make = WithId<MakeRecord>;
export type Product = WithId<ProductRecord> & { make: string };
export type Series = WithId<SeriesRecord>;

// Every record, keyed by id
export type Records = {
  makes: Record<string, Make>;
  products: Record<string, Product>;
  series: Record<string, Series>;
};
