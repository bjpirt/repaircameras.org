import { readJsonEntries } from "../../lib/build/readEntries.ts";
import { generateThumbnail } from "../../lib/build/thumbnail.ts";
import { parseEntry } from "../../lib/schemas/parseEntry.ts";
import { LinkEntrySchema } from "../../lib/schemas/link.ts";

const LINKS_DIR = "site/_data/links";

// External resources (videos, articles), keyed by id (the JSON file's name)
const links = async () => {
  const output = {};

  for (const { id, path, raw } of await readJsonEntries(LINKS_DIR)) {
    const entry = parseEntry(LinkEntrySchema, path, raw);
    const thumbnail = await generateThumbnail(`${LINKS_DIR}/${id}.jpg`, {
      outputDir: "_site/img/links",
      urlPath: "/img/links/",
    });
    output[id] = { ...entry, thumbnail };
  }

  return output;
};

export default links;
