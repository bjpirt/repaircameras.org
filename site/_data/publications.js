import { readJsonEntries } from "../../lib/build/readEntries.ts";
import { parseEntry } from "../../lib/schemas/parseEntry.ts";
import { PublicationEntrySchema } from "../../lib/schemas/publication.ts";

const PUBLICATIONS_DIR = "site/_data/publications";

// Publication metadata only — the issues themselves live in _data/ia and are
// joined on the publication id at render time (see lib/publications.ts)
const publications = async () => {
  const output = {};

  for (const { id, path, raw } of await readJsonEntries(PUBLICATIONS_DIR)) {
    const entry = parseEntry(PublicationEntrySchema, path, raw);
    output[id] = { ...entry, id, url: `/publications/${id}/` };
  }

  return output;
};

export default publications;
