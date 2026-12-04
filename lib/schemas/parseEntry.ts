import type { z } from "zod";

// Validates the contents of one data file against its schema, naming the file
// and every problem in the error so a failed build points straight at the fix
export function parseEntry<Schema extends z.ZodType>(
  schema: Schema,
  path: string,
  raw: unknown,
): z.infer<Schema> {
  const result = schema.safeParse(raw);
  if (result.success) return result.data;

  const problems = result.error.issues
    .map((issue) => `${issue.path.join(".") || "entry"}: ${issue.message}`)
    .join("; ");
  throw new Error(`${path} is invalid: ${problems}`);
}
