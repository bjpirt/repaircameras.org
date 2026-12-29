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
  legacySlugs: z
    .array(z.string().min(1))
    .optional()
    .describe("Older slugs mapped to this one when the importer reads library.json"),
});
export const ProductTypesSchema = z.array(ProductTypeSchema);
export type ProductType = z.infer<typeof ProductTypeSchema>;

// taxonomy/product-type-identification.json: identifying a product type from a filename
export const ProductTypeIdentificationSchema = z.strictObject({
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
  authorTitles: z
    .record(
      z.string().min(1),
      z.strictObject({
        label: z.string().min(1).describe("What the document is called in its title and description"),
        named: z
          .boolean()
          .describe(
            "Whether the title and description lead with the author ('ProSeal Canon Canonet Light Seal Installation Guide') or not ('Argus C3 Service Note'); the site shows the author either way",
          ),
      }),
    )
    .optional()
    .describe(
      "Authors whose documents of this kind are titled their own way, '[{author}] {make} {model} {label}': author (the row's AuthorOverride, exactly) to how",
    ),
});
export const DocTypesSchema = z.array(DocTypeSchema);
export type DocType = z.infer<typeof DocTypeSchema>;

// The periodicals and courses a document can belong to: data/series/{slug}.md
// records (lib/schemas/records.ts), listed here with their slugs.
// A document's DocType says what it is and its Series whose it is; a pair the
// series doesn't list is treated as a document with no series.
const seriesFields = {
  slug,
  title: z.string().min(1),
  hint: z.string().min(1).describe("How to recognise one, for the identify brief"),
  docTypes: z.array(slug).min(1).describe("The kinds of document the series has"),
  author: z.string().min(1).optional().describe("The author of every document in the series"),
  categories: z
    .record(slug, category)
    .optional()
    .describe("Overrides a doc type's category within the series"),
};

export const SeriesSchema = z.discriminatedUnion("kind", [
  z.strictObject({
    ...seriesFields,
    kind: z.literal("periodical").describe("A journal or magazine: its documents are publications"),
    importer: z
      .strictObject({
        folder: slug.describe("Its folder under processed-files/publications/, which two series may share"),
        issueProse: z
          .string()
          .min(1)
          .describe("How an issue's description names it ('The May 1976 issue of the SPT Journal')"),
        articleProse: z
          .string()
          .min(1)
          .optional()
          .describe("How an article's description names it ('SPT Journal article on the Nikon FG')"),
        articleTitleSuffix: z
          .string()
          .min(1)
          .optional()
          .describe("Follows an article's subject in its title ('Nikon FG SPT Article')"),
      })
      .describe("How the importer files and words its documents, matching what's already published"),
  }),
  z.strictObject({
    ...seriesFields,
    kind: z.literal("course").describe("A course: its documents are filed with manuals and articles"),
  }),
]);

// taxonomy/doc-type-identification.json: identifying a doc type (and series) from a filename
export const DocTypeIdentificationSchema = z.strictObject({
  rules: z
    .array(
      z.strictObject({
        docType: slug,
        series: slug.optional(),
        author: z
          .string()
          .min(1)
          .optional()
          .describe("The AuthorOverride a matching file is identified with"),
        keywords: z
          .array(z.string().min(1))
          .min(1)
          .optional()
          .describe("Matched within the filename, both folded to lowercase kebab-case"),
        paths: z
          .array(z.string().min(1))
          .min(1)
          .optional()
          .describe("Matched within the file's path under raw-files/, both folded to lowercase kebab-case"),
        note,
      }),
    )
    .describe("Tried in order; the first rule with a matching keyword or path wins"),
});

// taxonomy/topics.json: subjects a document can be about, beyond its products
export const TopicSchema = z.strictObject({
  slug,
  title: z.string().min(1),
});
export const TopicsSchema = z.array(TopicSchema);

const namedEntry = { slug, label: z.string().min(1) };

// taxonomy/styles.json: the kinds of product within a product type (a film
// camera can be a TLR). A type that isn't listed has no styles
export const StyleSchema = z.strictObject({
  ...namedEntry,
  title: z.string().min(1).describe("The heading of a search for it (Twin-lens reflex cameras)"),
  description: z.string().min(1).describe("One line under the heading, saying what they are"),
});
export type Style = z.infer<typeof StyleSchema>;
export const TypeStylesSchema = z.strictObject({
  productType: slug,
  styles: z.array(StyleSchema).min(1).describe("In the order the site lists them"),
});
export const StylesSchema = z.array(TypeStylesSchema);

// taxonomy/film.json: the film a camera takes
export const FilmSchema = z.strictObject({
  ...namedEntry,
  productTypes: z.array(slug).min(1).describe("The product types whose cameras can take it"),
});
export const FilmsSchema = z.array(FilmSchema);

// taxonomy/mounts.json: lens mounts, one per physical mount whatever its generation
export const MountSchema = z.strictObject({ ...namedEntry, note });
export const MountsSchema = z.array(MountSchema);

// Each taxonomy file and the schema it is checked against
export const TAXONOMY_FILES = {
  "product-types": ProductTypesSchema,
  "product-type-identification": ProductTypeIdentificationSchema,
  "doc-types": DocTypesSchema,
  "doc-type-identification": DocTypeIdentificationSchema,
  topics: TopicsSchema,
  styles: StylesSchema,
  film: FilmsSchema,
  mounts: MountsSchema,
} as const;

export type Series = z.infer<typeof SeriesSchema>;

// The taxonomy files, plus the series from their records
export type Taxonomy = {
  [Name in keyof typeof TAXONOMY_FILES]: z.infer<(typeof TAXONOMY_FILES)[Name]>;
} & { series: Series[] };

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
  duplicates("film", taxonomy.film.map((f) => f.slug));
  if (taxonomy.styles.some(({ styles }) => styles.some((s) => s.slug === "other"))) {
    problems.push("a style can't be called other, which finds products without one");
  }
  duplicates("mount", taxonomy.mounts.map((m) => m.slug));
  duplicates("styles for product type", taxonomy.styles.map((s) => s.productType));
  // Across every type, as a search names one alone: /search/?style=tlr
  duplicates("style", taxonomy.styles.flatMap((t) => t.styles.map((s) => s.slug)));
  for (const { productType } of taxonomy.styles) {
    if (!productTypes.has(productType)) problems.push(`styles names unknown product type ${productType}`);
  }
  for (const film of taxonomy.film) {
    for (const productType of film.productTypes) {
      if (!productTypes.has(productType)) problems.push(`film ${film.slug} names unknown product type ${productType}`);
    }
  }
  // The importer names a series' kind of document {series}-{docType}
  duplicates(
    "document key",
    [...docTypes, ...taxonomy.series.flatMap((s) => s.docTypes.map((d) => `${s.slug}-${d}`))],
  );

  const identification = taxonomy["product-type-identification"];
  for (const productType of [...identification.rules.map((r) => r.productType), identification.fallback]) {
    if (!productTypes.has(productType)) {
      problems.push(`product-type-identification names unknown product type ${productType}`);
    }
  }

  for (const s of taxonomy.series) {
    duplicates(`${s.slug} doc type`, s.docTypes);
    for (const d of s.docTypes) {
      if (!docTypes.has(d)) problems.push(`series ${s.slug} names unknown doc type ${d}`);
    }
    for (const d of Object.keys(s.categories ?? {})) {
      if (!s.docTypes.includes(d)) problems.push(`series ${s.slug} has a category for ${d}, which it doesn't list`);
    }
  }

  for (const rule of taxonomy["doc-type-identification"].rules) {
    if (!docTypes.has(rule.docType)) {
      problems.push(`doc-type-identification names unknown doc type ${rule.docType}`);
    }
    if (!rule.keywords && !rule.paths) {
      problems.push(`doc-type-identification: a ${rule.docType} rule has neither keywords nor paths`);
    }
    if (rule.series) {
      const s = series.get(rule.series);
      if (!s) problems.push(`doc-type-identification names unknown series ${rule.series}`);
      else if (!s.docTypes.includes(rule.docType)) {
        problems.push(`doc-type-identification: series ${rule.series} has no doc type ${rule.docType}`);
      }
    }
  }

  return problems;
}
