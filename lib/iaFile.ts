import type { IaEntry } from "./schemas/iaEntry";
import type { ImageCollection } from "./types/ImageMetadata";
import type IaFile from "./types/IaFile";

const ARCHIVE_BASE = "https://archive.org";

// An Internet Archive entry as the templates use it: its data plus where to
// read, download and embed it
export const toIaFile = (
  id: string,
  entry: IaEntry,
  thumbnail: ImageCollection,
): IaFile => ({
  ...entry,
  id,
  // The reader stays on the site: /files/{id}/ embeds the IA copy
  url: `/files/${id}/`,
  detailsUrl: `${ARCHIVE_BASE}/details/${entry.identifier}`,
  downloadUrl: `${ARCHIVE_BASE}/download/${entry.identifier}/${entry.file}`,
  embedUrl: `${ARCHIVE_BASE}/embed/${entry.identifier}`,
  thumbnail,
});
