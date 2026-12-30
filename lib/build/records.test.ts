import { afterEach, describe, it, expect } from "vitest";
import fs from "fs";
import Path from "path";
import { readRecords } from "./records";
import { readTaxonomy } from "./taxonomy";
import { parseSeriesFile, serializeSeriesFile, seriesPath } from "../recordFiles";

const DATA = Path.resolve(__dirname, "../../data");
const TAXONOMY = Path.resolve(__dirname, "../../taxonomy");

describe("the records in data/", () => {
  it("writes every series record back as it was", () => {
    const ids = fs.readdirSync(Path.join(DATA, "series")).map((f: string) => f.replace(/\.md$/, ""));
    expect(ids).toContain("spt-journal");
    for (const id of ids) {
      const text = fs.readFileSync(Path.join(DATA, "..", seriesPath(id)), "utf8");
      expect(serializeSeriesFile(parseSeriesFile(seriesPath(id), text)), id).toBe(text);
    }
  });

  it("are valid, and name makes and product types that exist", async () => {
    const records = readRecords(DATA, await readTaxonomy(TAXONOMY));
    expect(records.makes.nikon.name).toBe("Nikon");
    expect(records.products["nikon/f2"]).toMatchObject({ model: "F2", make: "nikon" });
    expect(records.series["spt-journal"].title).toBe("SPT Journal");
    // Reads all of them, which is slow on a busy computer
  }, 30_000);
});

describe("readRecords", () => {
  const dirs: string[] = [];
  afterEach(() => dirs.splice(0).forEach((d) => fs.rmSync(d, { recursive: true, force: true })));

  // A data/ holding the given files ({ "makes/nikon.md": "..." })
  const data = (files: Record<string, string>) => {
    const dir = fs.mkdtempSync(Path.join(fs.realpathSync(process.env.TMPDIR ?? "/tmp"), "data-"));
    dirs.push(dir);
    for (const [name, contents] of Object.entries(files)) {
      fs.mkdirSync(Path.dirname(Path.join(dir, name)), { recursive: true });
      fs.writeFileSync(Path.join(dir, name), contents);
    }
    return dir;
  };
  const nikon = "---\nname: Nikon\n---\n";

  it("reads a product's body as its description", async () => {
    const dir = data({ "makes/nikon.md": nikon,
      "products/nikon/f2.md": "---\nmodel: F2\nproductType: film-cameras\n---\n\nA camera.\n" });
    const { products } = readRecords(dir, await readTaxonomy(TAXONOMY));
    expect(products["nikon/f2"]).toMatchObject({ body: "A camera.", aliases: [] });
  });

  it("reads a numeric model as text", async () => {
    const dir = data({ "makes/nikon.md": nikon,
      "products/nikon/139.md": "---\nmodel: 139\nproductType: film-cameras\n---\n" });
    expect(readRecords(dir, await readTaxonomy(TAXONOMY)).products["nikon/139"].model).toBe("139");
  });

  it("refuses a product whose make has no record", async () => {
    const dir = data({ "products/canon/f-1.md": "---\nmodel: F-1\nproductType: film-cameras\n---\n" });
    await expect(async () => readRecords(dir, await readTaxonomy(TAXONOMY)))
      .rejects.toThrow("no make record data/makes/canon.md");
  });

  it("refuses an unknown product type", async () => {
    const dir = data({ "makes/nikon.md": nikon,
      "products/nikon/f2.md": "---\nmodel: F2\nproductType: spaceships\n---\n" });
    await expect(async () => readRecords(dir, await readTaxonomy(TAXONOMY)))
      .rejects.toThrow("productType spaceships isn't in taxonomy/product-types.json");
  });

  it("refuses a style its product type doesn't have", async () => {
    const dir = data({ "makes/nikon.md": nikon,
      "products/nikon/f2.md": "---\nmodel: F2\nproductType: film-cameras\nstyles:\n  - zoom\n---\n" });
    await expect(async () => readRecords(dir, await readTaxonomy(TAXONOMY)))
      .rejects.toThrow("products/nikon/f2.md: styles: zoom isn't one for film-cameras");
  });

  it("refuses a make name or alias another make has, whatever its case", async () => {
    const dir = data({ "makes/fuji.md": "---\nname: Fuji\naliases:\n  - Fujica\n---\n",
      "makes/fujica.md": "---\nname: FUJICA\n---\n" });
    await expect(async () => readRecords(dir, await readTaxonomy(TAXONOMY)))
      .rejects.toThrow("makes/fujica.md: FUJICA is also make fuji's name or alias");
  });

  it("names the file when a record is invalid", async () => {
    const dir = data({ "makes/nikon.md": "---\naliases: []\n---\n" });
    await expect(async () => readRecords(dir, await readTaxonomy(TAXONOMY)))
      .rejects.toThrow(/makes\/nikon\.md is invalid: name/);
  });
});
