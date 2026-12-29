import { readLibrary } from "../../lib/build/library.ts";
import { readRecords } from "../../lib/build/records.ts";
import { readTaxonomy } from "../../lib/build/taxonomy.ts";
import { buildBrowse } from "../../lib/browse.ts";
import { buildCatalog } from "../../lib/catalog.ts";
import { publishedDocuments } from "../../lib/documents.ts";

// The product type, style, mount, make and product pages, built from the records in data/ and
// the published documents' Products (see lib/catalog.ts
// and lib/browse.ts)
const catalog = async () => {
  const taxonomy = await readTaxonomy();
  const catalog = buildCatalog(
    readRecords("data", taxonomy),
    taxonomy["product-types"],
    publishedDocuments(readLibrary()),
  );
  return { ...catalog, browse: buildBrowse(catalog, taxonomy) };
};

export default catalog;
