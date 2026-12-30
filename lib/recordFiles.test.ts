import { describe, it, expect } from "vitest";
import {
  parseMakeFile,
  parseProductFile,
  parseSeriesFile,
  productPath,
  serializeMakeFile,
  serializeProductFile,
  serializeSeriesFile,
} from "./recordFiles";

describe("record files", () => {
  it("reads a product, with a numeric model as text", () => {
    const product = parseProductFile(
      productPath("contax/139"),
      "---\nmodel: 139\nproductType: film-cameras\n---\n\nThe 139 Quartz.\n",
    );
    expect(product).toEqual({
      model: "139",
      productType: "film-cameras",
      aliases: [],
      relatedLinks: [],
      troubleshooting: [],
      body: "The 139 Quartz.",
    });
  });

  it("writes a product as the migration wrote them, quoting a numeric model", () => {
    const text = serializeProductFile({
      model: "139",
      productType: "film-cameras",
      aliases: ["139Q"],
      relatedLinks: [],
      troubleshooting: [{ symptom: "Dead", cause: "Battery", solution: "Replace it" }],
      body: "The 139 Quartz.",
    });
    expect(text).toBe(
      '---\nmodel: "139"\nproductType: film-cameras\naliases:\n  - 139Q\ntroubleshooting:\n' +
        "  - symptom: Dead\n    cause: Battery\n    solution: Replace it\n---\n\nThe 139 Quartz.\n",
    );
    expect(parseProductFile("x", text)).toMatchObject({ model: "139", aliases: ["139Q"] });
  });

  it("round-trips a product's specs, after its type", () => {
    const text =
      "---\nmodel: 70-210mm f/3.5-4.5\nproductType: lenses\nstyles:\n  - zoom\nmounts:\n  - nikon-f\n" +
      "focalLength:\n  min: 70\n  max: 210\nmaxAperture: 3.5\naliases:\n  - X\n---\n\nA zoom.\n";
    expect(serializeProductFile(parseProductFile("x", text))).toBe(text);

    const camera = '---\nmodel: "635"\nproductType: film-cameras\nfilm:\n  - "120"\n  - 35mm\n---\n\nA TLR.\n';
    expect(serializeProductFile(parseProductFile("x", camera))).toBe(camera);
  });

  it("round-trips the notes on blank specs, as the importer writes them", () => {
    const text =
      "---\nmodel: Memo\nproductType: film-cameras\nfilm:\n  - 35mm\nspecsChecked:\n" +
      '  styles: "unsure: it\'s folding, or a box"\n  film: "none: x"\n  mounts: fixed\naliases:\n  - X\n---\n\nA camera.\n';
    expect(serializeProductFile(parseProductFile("x", text))).toBe(text);
    expect(() => parseProductFile("x", text.replace("mounts: fixed", "mounts: fixed lens"))).toThrow(/"board"/);
    expect(() => parseProductFile("x", text.replace('"none: x"', "fixed"))).toThrow(/none: /);
    expect(() => parseProductFile("x", text.replace("mounts:", "mount:"))).toThrow();
  });

  it("round-trips a make", () => {
    const make = { name: "Nikon", aliases: ["Nikkormat"], body: "" };
    expect(parseMakeFile("x", serializeMakeFile(make))).toEqual(make);
    expect(serializeMakeFile({ name: "Agfa", aliases: [], body: "" })).toBe("---\nname: Agfa\n---\n\n\n");
  });

  it("changes a series' title, description and cover and keeps its other fields where they were", () => {
    const text =
      "---\ntitle: SPT Journal\nhint: Its issues\ndocTypes:\n  - issue\nkind: periodical\n" +
      "importer:\n  folder: spt-journal\n  issueProse: SPT Journal\ncover: issue-1\n---\n\nOld.\n";
    const series = parseSeriesFile("x", text);
    expect(serializeSeriesFile({ ...series, title: "The SPT Journal", cover: undefined, body: "New." })).toBe(
      "---\ntitle: The SPT Journal\nhint: Its issues\ndocTypes:\n  - issue\nkind: periodical\n" +
        "importer:\n  folder: spt-journal\n  issueProse: SPT Journal\n---\n\nNew.\n",
    );
  });

  it("names the file when a record is invalid", () => {
    expect(() => parseProductFile("data/products/x/y.md", "---\nmodel: Y\n---\n")).toThrow("data/products/x/y.md");
  });
});
