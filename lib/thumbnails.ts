import type { ImageCollection } from "./types/ImageMetadata";

// Width thumbnails are made at: twice the most they're shown at, so they're
// sharp on high-resolution screens. A smaller picture is left at its own width
export const THUMBNAIL_WIDTH = 220;

// Shown for a resource that has no thumbnail image yet
export const PLACEHOLDER_THUMBNAIL_URL = "/static/img/file-placeholder.svg";

// The collection for a resource whose thumbnail image doesn't exist
export const NO_THUMBNAIL: ImageCollection = { webp: [] };

export const thumbnailUrl = (images: ImageCollection | undefined): string =>
  images?.webp[0]?.url ?? PLACEHOLDER_THUMBNAIL_URL;
