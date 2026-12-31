import fs from "fs";
import { COVERS_DIR, coverUrl } from "../../lib/covers.ts";
import { readLibrary } from "../../lib/build/library.ts";
import { generateThumbnail } from "../../lib/build/thumbnail.ts";
import { publishedDocuments } from "../../lib/documents.ts";
import { toIaFile } from "../../lib/iaFile.ts";

// Files hosted on the Internet Archive, keyed by id: the published rows of
// importer/library.json, read as the importer stored them. A document with no
// cover yet gets the placeholder
const ia = async () => {
  const output = {};

  for (const { id, entry, products, related, docType } of publishedDocuments(readLibrary())) {
    const coverPath = `${COVERS_DIR}/${id}.jpg`;
    const thumbnail = await generateThumbnail(coverPath, {
      outputDir: "_site/img/ia",
      urlPath: "/img/ia/",
    });
    const cover = fs.existsSync(coverPath) ? coverUrl(id) : undefined;
    output[id] = { ...toIaFile(id, entry, thumbnail), cover, products, related, docType };
  }

  return output;
};

export default ia;
