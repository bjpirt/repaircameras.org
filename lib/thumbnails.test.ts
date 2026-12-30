import { describe, it, expect } from "vitest";
import type ImageMetadata from "./types/ImageMetadata";
import { NO_THUMBNAIL, PLACEHOLDER_THUMBNAIL_URL, thumbnailUrl } from "./thumbnails";

const image = (width: number, url: string): ImageMetadata => ({
  format: "webp",
  width,
  height: width,
  url,
  sourceType: "image/webp",
  srcset: url,
  filename: url,
  outputPath: url,
  size: 1,
});

describe("thumbnailUrl", () => {
  it("returns the picture, whatever width it was made at", () => {
    expect(thumbnailUrl({ webp: [image(220, "/img/a.webp")] })).toBe("/img/a.webp");
    // One smaller than thumbnails are made keeps its own
    expect(thumbnailUrl({ webp: [image(180, "/img/b.webp")] })).toBe("/img/b.webp");
  });

  it("returns the placeholder when there's no thumbnail", () => {
    expect(thumbnailUrl(NO_THUMBNAIL)).toBe(PLACEHOLDER_THUMBNAIL_URL);
    expect(thumbnailUrl(undefined)).toBe(PLACEHOLDER_THUMBNAIL_URL);
  });
});
