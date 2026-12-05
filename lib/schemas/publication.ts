import { z } from "zod";

// A run of issues such as a journal, as stored in
// site/_data/publications/{id}.json. The issues themselves are Internet
// Archive entries tagged with the publication id.
export const PublicationEntrySchema = z.object({
  title: z.string().min(1, "Title is required"),
  description: z.string().default(""),
  // Id of the issue whose cover represents the publication; defaults to the
  // first issue when unset
  cover: z.string().min(1).optional(),
});

export type PublicationEntry = z.infer<typeof PublicationEntrySchema>;

// Writes a publication as site/_data/publications/{id}.json
export function serializePublicationEntry({ title, description, cover }: PublicationEntry): string {
  return JSON.stringify({ title, description, cover }, null, 2) + "\n";
}
