#!/usr/bin/env -S npx tsx
// Checks the generated site's references before it's built: every product's
// links exist and every redirect goes to a page the site builds. Warns about
// published documents that no product, publication or the Library lists, and
// links that no product lists.
// Run with: npx tsx bin/check-links.ts
import fs from "fs";
import { readLibrary } from "../lib/build/library.ts";
import { readRecords } from "../lib/build/records.ts";
import { readTaxonomy } from "../lib/build/taxonomy.ts";
import { browseUrls, buildBrowse } from "../lib/browse.ts";
import { buildCatalog } from "../lib/catalog.ts";
import { checkCatalog } from "../lib/catalogChecks.ts";
import { publishedDocuments } from "../lib/documents.ts";
import { buildLibrary } from "../lib/library.ts";
import { redirectList } from "../lib/redirects.ts";

const LINKS_DIR = "site/_data/links";
// Pages written by hand rather than generated (publications are built from
// their own data, and listed by the redirect check only as their index)
const OTHER_PAGES = ["/", "/about/", "/contributing/", "/open-source/", "/publications/"];

const taxonomy = await readTaxonomy();
const documents = publishedDocuments(readLibrary());
const catalog = buildCatalog(readRecords("data", taxonomy), taxonomy["product-types"], documents);
const linkIds = fs
  .readdirSync(LINKS_DIR)
  .filter((name) => name.endsWith(".json"))
  .map((name) => name.replace(/\.json$/, ""));
const redirects = redirectList(JSON.parse(fs.readFileSync("site/_data/redirects.json", "utf8")));

const otherPages = [...OTHER_PAGES, ...browseUrls(buildBrowse(catalog, taxonomy))];
const library = buildLibrary(documents, taxonomy["doc-types"]);
const { broken, unused } = checkCatalog(catalog, documents, linkIds, redirects, otherPages, library);

for (const message of unused) console.warn(`Unused: ${message}`);
for (const message of broken) console.error(`Broken: ${message}`);

if (broken.length > 0) {
  console.error(`\n${broken.length} broken reference(s) found.`);
  process.exit(1);
}
console.log("All file and link references OK.");
