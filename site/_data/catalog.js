import { readLibrary } from "../../lib/build/library.ts";
import { readRecords } from "../../lib/build/records.ts";
import { readTaxonomy } from "../../lib/build/taxonomy.ts";
import { buildCatalog } from "../../lib/catalog.ts";
import { publishedDocuments } from "../../lib/documents.ts";

// The product type, make and product pages, built from the records in data/ and
// the published documents' Products (see lib/catalog.ts)
const catalog = async () => {
  const taxonomy = await readTaxonomy();
  return buildCatalog(
    readRecords("data", taxonomy),
    taxonomy["product-types"],
    publishedDocuments(readLibrary()),
  );
};

export default catalog;
