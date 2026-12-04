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
  it("returns the webp image at the thumbnail width", () => {
    const images = {
      webp: [image(220, "/img/large.webp"), image(110, "/img/small.webp")],
      jpeg: [],
    };
    expect(thumbnailUrl(images)).toBe("/img/small.webp");
  });

  it("returns the placeholder when there's no thumbnail", () => {
    expect(thumbnailUrl(NO_THUMBNAIL)).toBe(PLACEHOLDER_THUMBNAIL_URL);
    expect(thumbnailUrl(undefined)).toBe(PLACEHOLDER_THUMBNAIL_URL);
  });

  it("returns the placeholder when no image matches the width", () => {
    expect(thumbnailUrl({ webp: [image(220, "/img/large.webp")], jpeg: [] })).toBe(
      PLACEHOLDER_THUMBNAIL_URL,
    );
  });
});
