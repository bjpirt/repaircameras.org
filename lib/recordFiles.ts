import { parseFrontmatter, stringifyFrontmatter } from "./frontmatter";
import { parseEntry } from "./schemas/parseEntry";
import {
  MakeRecordSchema,
  ProductRecordSchema,
  type MakeRecord,
  type ProductRecord,
} from "./schemas/records";

// Reading and writing one make or product record (data/makes/{make}.md,
// data/products/{make}/{model}.md) as text, for the admin. The build reads
// them all at once with lib/build/records.ts.

export const makePath = (id: string) => `data/makes/${id}.md`;
export const productPath = (id: string) => `data/products/${id}.md`;

export type MakeFile = MakeRecord & { body: string };
export type ProductFile = ProductRecord & { body: string };

export function parseMakeFile(path: string, text: string): MakeFile {
  const { attributes, body } = parseFrontmatter(text);
  return { ...parseEntry(MakeRecordSchema, path, attributes), body };
}

export function parseProductFile(path: string, text: string): ProductFile {
  const { attributes, body } = parseFrontmatter(text);
  return { ...parseEntry(ProductRecordSchema, path, attributes), body };
}

// Fields in the order the records are written in; empty lists are left out
export const serializeMakeFile = ({ name, aliases, body }: MakeFile): string =>
  stringifyFrontmatter({ name, aliases }, body);

export const serializeProductFile = ({
  model,
  productType,
  aliases,
  relatedLinks,
  troubleshooting,
  body,
}: ProductFile): string =>
  stringifyFrontmatter({ model, productType, aliases, relatedLinks, troubleshooting }, body);
