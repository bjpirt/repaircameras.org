import { z } from "zod";

// An external resource (a video, article or guide), as stored in
// site/_data/links/{id}.json alongside a {id}.jpg thumbnail
export const LinkEntrySchema = z.object({
  title: z.string().min(1, "Title is required"),
  url: z.url("URL must be a full web address"),
  description: z.string().default(""),
});

export type LinkEntry = z.infer<typeof LinkEntrySchema>;

// Writes a link as site/_data/links/{id}.json
export function serializeLinkEntry({ title, url, description }: LinkEntry): string {
  return JSON.stringify({ title, url, description }, null, 2) + "\n";
}
