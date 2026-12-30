import { parseFrontmatter, stringifyFrontmatter } from "./frontmatter";
import { pickSpecs } from "./productSpecs";
import { parseEntry } from "./schemas/parseEntry";
import {
  MakeRecordSchema,
  ProductRecordSchema,
  SeriesRecordSchema,
  type MakeRecord,
  type ProductRecord,
  type SeriesRecord,
} from "./schemas/records";

// Reading and writing one make, product or series record (data/makes/{make}.md,
// data/products/{make}/{model}.md, data/series/{slug}.md) as text, for the admin. The build reads
// them all at once with lib/build/records.ts.

export const makePath = (id: string) => `data/makes/${id}.md`;
export const productPath = (id: string) => `data/products/${id}.md`;
export const seriesPath = (id: string) => `data/series/${id}.md`;

export type MakeFile = MakeRecord & { body: string };
export type ProductFile = ProductRecord & { body: string };
export type SeriesFile = SeriesRecord & { body: string };

export function parseMakeFile(path: string, text: string): MakeFile {
  const { attributes, body } = parseFrontmatter(text);
  return { ...parseEntry(MakeRecordSchema, path, attributes), body };
}

export function parseProductFile(path: string, text: string): ProductFile {
  const { attributes, body } = parseFrontmatter(text);
  return { ...parseEntry(ProductRecordSchema, path, attributes), body };
}

// A series keeps its fields in the order they're written in, since the admin
// edits only its title, description and cover and leaves the importer's
// fields as they are
export function parseSeriesFile(path: string, text: string): SeriesFile {
  const { attributes, body } = parseFrontmatter(text);
  return { ...attributes, ...parseEntry(SeriesRecordSchema, path, attributes), body } as SeriesFile;
}

export const serializeSeriesFile = ({ body, ...fields }: SeriesFile): string =>
  stringifyFrontmatter(fields, body);

// Fields in the order the records are written in; empty lists are left out
export const serializeMakeFile = ({ name, aliases, body }: MakeFile): string =>
  stringifyFrontmatter({ name, aliases }, body);

export const serializeProductFile = ({
  model,
  productType,
  aliases,
  relatedLinks,
  troubleshooting,
  specsChecked,
  body,
  ...specs
}: ProductFile): string =>
  stringifyFrontmatter(
    {
      model,
      productType,
      ...pickSpecs(specs),
      ...(specsChecked ? { specsChecked } : {}),
      aliases,
      relatedLinks,
      troubleshooting,
    },
    body,
  );
