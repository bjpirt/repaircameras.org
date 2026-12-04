import { readJsonEntries } from "../../lib/build/readEntries.ts";
import { generateThumbnail } from "../../lib/build/thumbnail.ts";
import { parseIaEntry } from "../../lib/schemas/iaEntry.ts";
import { toIaFile } from "../../lib/iaFile.ts";

const IA_DIR = "site/_data/ia";

// Files hosted on the Internet Archive, keyed by id (the JSON file's name).
// Invalid entries and ones still waiting for their upload fail the build.
const ia = async () => {
  const output = {};

  for (const { id, raw } of await readJsonEntries(IA_DIR)) {
    const entry = parseIaEntry(id, raw);
    const thumbnail = await generateThumbnail(`${IA_DIR}/${id}.jpg`, {
      outputDir: "_site/img/ia",
      urlPath: "/img/ia/",
    });
    output[id] = toIaFile(id, entry, thumbnail);
  }

  return output;
};

export default ia;
