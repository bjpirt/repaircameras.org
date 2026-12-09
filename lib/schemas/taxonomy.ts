import { z } from "zod";

// The shared vocabularies in taxonomy/*.json, read by the site and the importer.
// These schemas are the source of truth: bin/export-taxonomy-schemas.ts writes
// them out as JSON Schema to taxonomy/schemas/, which the importer (Python)
// validates the same files against.

const slug = z
  .string()
  .regex(/^[a-z0-9]+(-[a-z0-9]+)*$/, "Must be a lowercase kebab-case slug");

const note = z
  .string()
  .min(1)
  .optional()
  .describe("Why the entry is as it is, for whoever edits it next");

const category = z
  .enum(["manuals", "articles"])
  .describe("The coarse category a document of this kind belongs to");

// taxonomy/product-types.json: the kinds of equipment a product can be
export const ProductTypeSchema = z.strictObject({
  slug,
  label: z.string().min(1),
  section: slug.describe("The site section its pages live under"),
  legacySlugs: z
    .array(z.string().min(1))
    .optional()
    .describe("Older slugs mapped to this one when the importer reads library.json"),
});
export const ProductTypesSchema = z.array(ProductTypeSchema);

// taxonomy/product-type-guesses.json: guessing a product type from a filename
export const ProductTypeGuessesSchema = z.strictObject({
  rules: z
    .array(
      z.strictObject({
        productType: slug,
        pattern: z
          .string()
          .min(1)
          .describe("A regular expression over the lower-cased filename with spaces and underscores turned into '-'"),
        note,
      }),
    )
    .describe("Tried in order; the first rule that matches wins"),
  fallback: slug.describe("The product type when no rule matches"),
});

// taxonomy/doc-types.json: what a document is, whoever published it
export const DocTypeSchema = z.strictObject({
  slug,
  display: z.string().min(1),
  category: category.optional(),
  issue: z
    .literal(true)
    .optional()
    .describe("A whole issue of a periodical, identified by its issue date"),
  hint: z.string().min(1).describe("How to recognise one, for the identify brief"),
});
export const DocTypesSchema = z.array(DocTypeSchema);

// taxonomy/series.json: the publications and courses a document can belong to
export const SeriesDocTypeSchema = z.strictObject({
  docType: slug,
  slug: slug.describe(
    "Names this kind of document in the series: used in filenames and Internet Archive identifiers",
  ),
  display: z.string().min(1),
  category: category.optional().describe("Overrides the doc type's category"),
  titleSuffix: z
    .string()
    .min(1)
    .optional()
    .describe("An article's title is its subject followed by this ('Nikon FG SPT Article')"),
  prose: z
    .string()
    .min(1)
    .optional()
    .describe("How an article's description names the publication ('SPT Journal article on …')"),
});

export const SeriesSchema = z.strictObject({
  slug,
  display: z.string().min(1),
  hint: z.string().min(1).describe("How to recognise one, for the identify brief"),
  publication: z
    .object({
      folder: slug.describe("Its folder under processed-files/publications/, which two series may share"),
      issueProse: z
        .string()
        .min(1)
        .describe("How an issue's description names it ('The May 1976 issue of the SPT Journal')"),
    })
    .optional()
    .describe("Set for a periodical: its documents are publications, authored by the series"),
  author: z.string().min(1).optional().describe("The author of every document in the series"),
  docTypes: z.array(SeriesDocTypeSchema).min(1),
});
export const SeriesListSchema = z.array(SeriesSchema);

// taxonomy/doc-type-guesses.json: guessing a doc type (and series) from a filename
export const DocTypeGuessesSchema = z.strictObject({
  rules: z
    .array(
      z.strictObject({
        docType: slug,
        series: slug.optional(),
        keywords: z
          .array(z.string().min(1))
          .min(1)
          .describe("Matched within the filename, both folded to lowercase kebab-case"),
        note,
      }),
    )
    .describe("Tried in order; the first rule with a matching keyword wins"),
});

// taxonomy/makes.json: canonical manufacturer names and what else they're called
export const MakeSchema = z.strictObject({
  name: z.string().min(1),
  aliases: z
    .array(z.string().min(1))
    .optional()
    .describe("Other names in filenames that mean this make (Fujica means Fuji)"),
});
export const MakesSchema = z.array(MakeSchema);

// taxonomy/topics.json: subjects a document can be about, beyond its products
export const TopicSchema = z.strictObject({
  slug,
  title: z.string().min(1),
});
export const TopicsSchema = z.array(TopicSchema);

// Each taxonomy file and the schema it is checked against
export const TAXONOMY_FILES = {
  "product-types": ProductTypesSchema,
  "product-type-guesses": ProductTypeGuessesSchema,
  "doc-types": DocTypesSchema,
  series: SeriesListSchema,
  "doc-type-guesses": DocTypeGuessesSchema,
  makes: MakesSchema,
  topics: TopicsSchema,
} as const;

export type Taxonomy = {
  [Name in keyof typeof TAXONOMY_FILES]: z.infer<(typeof TAXONOMY_FILES)[Name]>;
};

// Problems no single file's schema can see: references between the files,
// and slugs or names used twice
export function taxonomyProblems(taxonomy: Taxonomy): string[] {
  const problems: string[] = [];
  const duplicates = (what: string, values: string[]) => {
    const seen = new Set<string>();
    for (const value of values) {
      if (seen.has(value)) problems.push(`${what} ${value} is listed twice`);
      seen.add(value);
    }
  };

  const productTypes = new Set(taxonomy["product-types"].map((p) => p.slug));
  const docTypes = new Set(taxonomy["doc-types"].map((d) => d.slug));
  const series = new Map(taxonomy.series.map((s) => [s.slug, s]));

  duplicates("product type", taxonomy["product-types"].map((p) => p.slug));
  duplicates("doc type", taxonomy["doc-types"].map((d) => d.slug));
  duplicates("series", taxonomy.series.map((s) => s.slug));
  duplicates("topic", taxonomy.topics.map((t) => t.slug));
  duplicates(
    "document slug",
    [...docTypes, ...taxonomy.series.flatMap((s) => s.docTypes.map((d) => d.slug))],
  );
  duplicates(
    "make or alias",
    taxonomy.makes.flatMap((m) => [m.name, ...(m.aliases ?? [])].map((n) => n.toLowerCase())),
  );

  const guesses = taxonomy["product-type-guesses"];
  for (const productType of [...guesses.rules.map((r) => r.productType), guesses.fallback]) {
    if (!productTypes.has(productType)) {
      problems.push(`product-type-guesses names unknown product type ${productType}`);
    }
  }

  for (const s of taxonomy.series) {
    duplicates(`${s.slug} doc type`, s.docTypes.map((d) => d.docType));
    for (const d of s.docTypes) {
      if (!docTypes.has(d.docType)) problems.push(`series ${s.slug} names unknown doc type ${d.docType}`);
    }
  }

  for (const rule of taxonomy["doc-type-guesses"].rules) {
    if (!docTypes.has(rule.docType)) {
      problems.push(`doc-type-guesses names unknown doc type ${rule.docType}`);
    }
    if (rule.series) {
      const s = series.get(rule.series);
      if (!s) problems.push(`doc-type-guesses names unknown series ${rule.series}`);
      else if (!s.docTypes.some((d) => d.docType === rule.docType)) {
        problems.push(`doc-type-guesses: series ${rule.series} has no doc type ${rule.docType}`);
      }
    }
  }

  return problems;
}
