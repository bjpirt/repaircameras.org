import { describe, it, expect } from "vitest";
import { parseMakeFile, parseProductFile, productPath, serializeMakeFile, serializeProductFile } from "./recordFiles";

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

  it("round-trips a make", () => {
    const make = { name: "Nikon", aliases: ["Nikkormat"], body: "" };
    expect(parseMakeFile("x", serializeMakeFile(make))).toEqual(make);
    expect(serializeMakeFile({ name: "Agfa", aliases: [], body: "" })).toBe("---\nname: Agfa\n---\n\n\n");
  });

  it("names the file when a record is invalid", () => {
    expect(() => parseProductFile("data/products/x/y.md", "---\nmodel: Y\n---\n")).toThrow("data/products/x/y.md");
  });
});
