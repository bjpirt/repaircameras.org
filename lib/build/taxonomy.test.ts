import { afterEach, describe, it, expect } from "vitest";
import fs from "fs";
import Path from "path";
import { readTaxonomy, taxonomyJsonSchemas } from "./taxonomy";

const TAXONOMY = Path.resolve(__dirname, "../../taxonomy");

describe("the taxonomy files", () => {
  it("are valid and consistent", async () => {
    const taxonomy = await readTaxonomy(TAXONOMY);
    expect(taxonomy["doc-types"].map((d) => d.slug)).toContain("service-manual");
  });

  it("have their JSON Schemas exported (run npx tsx bin/export-taxonomy-schemas.ts)", () => {
    for (const [name, contents] of Object.entries(taxonomyJsonSchemas())) {
      expect(fs.readFileSync(Path.join(TAXONOMY, "schemas", name), "utf8"), name).toBe(contents);
    }
  });
});

describe("readTaxonomy", () => {
  const copies: string[] = [];
  // A writable copy of taxonomy/, removed after the test
  const copyTaxonomy = () => {
    const dir = fs.mkdtempSync(Path.join(fs.realpathSync(process.env.TMPDIR ?? "/tmp"), "taxonomy-"));
    fs.cpSync(TAXONOMY, dir, { recursive: true });
    copies.push(dir);
    return dir;
  };
  afterEach(() => {
    for (const dir of copies.splice(0)) fs.rmSync(dir, { recursive: true });
  });

  it("names the file and the problem when one is invalid", async () => {
    const dir = copyTaxonomy();
    fs.writeFileSync(Path.join(dir, "topics.json"), JSON.stringify([{ slug: "Bad Slug", title: "x" }]));

    await expect(readTaxonomy(dir)).rejects.toThrow(
      `${Path.join(dir, "topics.json")} is invalid: 0.slug: Must be a lowercase kebab-case slug`,
    );
  });

  it("reports files that disagree with each other", async () => {
    const dir = copyTaxonomy();
    fs.writeFileSync(
      Path.join(dir, "doc-type-identification.json"),
      JSON.stringify({ rules: [{ docType: "brochure", keywords: ["brochure"] }] }),
    );

    await expect(readTaxonomy(dir)).rejects.toThrow(
      `${dir} is inconsistent: doc-type-identification names unknown doc type brochure`,
    );
  });
});
