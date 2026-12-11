import { readLibrary } from "../../lib/build/library.ts";
import { readTaxonomy } from "../../lib/build/taxonomy.ts";
import { publishedDocuments } from "../../lib/documents.ts";
import { buildLibrary } from "../../lib/library.ts";

// The Library page: published documents about no product, grouped by doc type
// (see lib/library.ts)
const library = async () => {
  const taxonomy = await readTaxonomy();
  return buildLibrary(publishedDocuments(readLibrary()), taxonomy["doc-types"]);
};

export default library;
