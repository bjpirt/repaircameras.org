import { readLibrary } from "../../lib/build/library.ts";
import { generateThumbnail } from "../../lib/build/thumbnail.ts";
import { publishedDocuments } from "../../lib/documents.ts";
import { toIaFile } from "../../lib/iaFile.ts";

// Each document's thumbnail, keyed by its id
const THUMBNAIL_DIR = "site/_data/ia";

// Files hosted on the Internet Archive, keyed by id: the published rows of
// importer/library.json, read as the importer stored them
const ia = async () => {
  const output = {};

  for (const { id, entry, products, related, docType } of publishedDocuments(readLibrary())) {
    const thumbnail = await generateThumbnail(`${THUMBNAIL_DIR}/${id}.jpg`, {
      outputDir: "_site/img/ia",
      urlPath: "/img/ia/",
    });
    output[id] = { ...toIaFile(id, entry, thumbnail), products, related, docType };
  }

  return output;
};

export default ia;
