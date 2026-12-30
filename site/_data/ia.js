import fs from "fs";
import { COVERS_DIR, coverUrl } from "../../lib/covers.ts";
import { readLibrary } from "../../lib/build/library.ts";
import { generateThumbnail } from "../../lib/build/thumbnail.ts";
import { publishedDocuments } from "../../lib/documents.ts";
import { toIaFile } from "../../lib/iaFile.ts";

// The Internet Archive's small picture of each document, named by its id: the
// thumbnail of one with no cover yet
const IA_THUMBNAIL_DIR = "site/_data/ia";

// Files hosted on the Internet Archive, keyed by id: the published rows of
// importer/library.json, read as the importer stored them
const ia = async () => {
  const output = {};

  for (const { id, entry, products, related, docType } of publishedDocuments(readLibrary())) {
    const coverPath = `${COVERS_DIR}/${id}.jpg`;
    const hasCover = fs.existsSync(coverPath);
    const thumbnail = await generateThumbnail(hasCover ? coverPath : `${IA_THUMBNAIL_DIR}/${id}.jpg`, {
      outputDir: "_site/img/ia",
      urlPath: "/img/ia/",
    });
    const cover = hasCover ? coverUrl(id) : undefined;
    output[id] = { ...toIaFile(id, entry, thumbnail), cover, products, related, docType };
  }

  return output;
};

export default ia;
