#!/usr/bin/env -S npx tsx
// Checks every camera and lens page only lists files and links that exist.
// Run with: npx tsx bin/check-links.ts
import fs from "fs";
import path from "path";
import { parseFrontmatter } from "../lib/frontmatter.ts";
import { checkReferences, type PageReferences } from "../lib/references.ts";

const SECTIONS = ["site/cameras", "site/lenses"];
const IA_DIR = "site/_data/ia";
const LINKS_DIR = "site/_data/links";

const asList = (value: unknown): string[] => (Array.isArray(value) ? value.map(String) : []);

function readPages(dir: string): PageReferences[] {
  return fs.readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const fullPath = path.join(dir, entry.name);
    if (entry.isDirectory()) return readPages(fullPath);
    if (!entry.name.endsWith(".md") || entry.name === "index.md") return [];

    const { attributes } = parseFrontmatter(fs.readFileSync(fullPath, "utf8"));
    return [
      {
        path: fullPath,
        relatedArchives: asList(attributes.relatedArchives),
        relatedLinks: asList(attributes.relatedLinks),
      },
    ];
  });
}

const jsonIds = (dir: string) =>
  fs.readdirSync(dir).filter((name) => name.endsWith(".json")).map((name) => name.replace(/\.json$/, ""));

const files = jsonIds(IA_DIR).map((id) => ({
  id,
  publication: JSON.parse(fs.readFileSync(`${IA_DIR}/${id}.json`, "utf8")).publication,
}));

const { broken, unused } = checkReferences(SECTIONS.flatMap(readPages), files, jsonIds(LINKS_DIR));

for (const message of unused) console.warn(`Unused: ${message}`);
for (const message of broken) console.error(`Broken: ${message}`);

if (broken.length > 0) {
  console.error(`\n${broken.length} broken reference(s) found.`);
  process.exit(1);
}
console.log("All file and link references OK.");
