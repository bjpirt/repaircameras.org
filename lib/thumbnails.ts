import type { ImageCollection } from "./types/ImageMetadata";

// Width every resource thumbnail is generated and displayed at
export const THUMBNAIL_WIDTH = 110;

// Shown for a resource that has no thumbnail image yet
export const PLACEHOLDER_THUMBNAIL_URL = "/static/img/file-placeholder.svg";

// The collection for a resource whose thumbnail image doesn't exist
export const NO_THUMBNAIL: ImageCollection = { webp: [], jpeg: [] };

export const thumbnailUrl = (
  images: ImageCollection | undefined,
  width = THUMBNAIL_WIDTH,
): string =>
  images?.webp.find((image) => image.width === width)?.url ??
  PLACEHOLDER_THUMBNAIL_URL;
