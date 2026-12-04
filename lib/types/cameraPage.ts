import { z } from "zod";

export const TroubleshootingEntrySchema = z.object({
  symptom: z.string().min(1, "Symptom is required"),
  cause: z.string().min(1, "Cause is required"),
  solution: z.string().min(1, "Solution is required"),
});

// A camera or lens page (site/{cameras,lenses}/{manufacturer}/{model}.md)
export const CameraPageSchema = z.object({
  manufacturer: z.string().min(1, "Manufacturer is required"),
  // YAML reads purely numeric models (e.g. `model: 139`) as numbers
  model: z
    .union([z.string(), z.number()])
    .transform(String)
    .pipe(z.string().min(1, "Model is required")),
  body: z.string(),
  relatedFiles: z.array(z.string()),
  relatedLinks: z.array(z.string()),
  // Files hosted on the Internet Archive (site/_data/ia/{id}.json)
  relatedArchives: z.array(z.string()).default([]),
  // Other names the model was sold under, e.g. the Nikon F55 is the N55 in the US
  aliases: z.array(z.string()).default([]),
  troubleshooting: z.array(TroubleshootingEntrySchema),
  // Frontmatter the editor doesn't manage (layout, tags and anything added by
  // hand), written back unchanged so saving never loses it
  otherFrontmatter: z.record(z.string(), z.unknown()).default({}),
});

export type TroubleshootingEntry = z.infer<typeof TroubleshootingEntrySchema>;
export type CameraPage = z.infer<typeof CameraPageSchema>;
