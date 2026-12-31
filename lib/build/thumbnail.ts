// Build-time only (Node): used by the Eleventy data files, never by the admin
import fs from "fs";
import Path from "path";
import Image from "@11ty/eleventy-img";
import type { ImageCollection } from "../types/ImageMetadata";
import { NO_THUMBNAIL, THUMBNAIL_WIDTH } from "../thumbnails";

type Options = {
  // Where the resized images are written, e.g. "_site/img/ia"
  outputDir: string;
  // The public path they're served from, e.g. "/img/ia/"
  urlPath: string;
};

// Resizes a resource's thumbnail for display. A resource can be added before
// its thumbnail, so a missing image is reported and shown as a placeholder
// rather than failing the build.
export async function generateThumbnail(
  imagePath: string,
  { outputDir, urlPath }: Options,
): Promise<ImageCollection> {
  if (!fs.existsSync(imagePath)) {
    console.warn(`[thumbnails] No thumbnail at ${imagePath}, using the placeholder`);
    return NO_THUMBNAIL;
  }

  return (await Image(imagePath, {
    widths: [THUMBNAIL_WIDTH],
    formats: ["webp"],
    outputDir,
    urlPath,
    filenameFormat: (hash: string, src: string, width: number, format: string) =>
      `${Path.parse(src).name}-${hash}-${width}.${format}`,
  })) as ImageCollection;
}
