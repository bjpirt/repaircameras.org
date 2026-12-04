import { describe, it, expect } from "vitest";
import { alsoKnownAs } from "./aliases";
import { isSection, itemPath, manufacturerPath } from "./sections";
import { isValidSlug, slugify } from "./slug";

describe("sections", () => {
  it("recognises the cameras and lenses sections", () => {
    expect(isSection("cameras")).toBe(true);
    expect(isSection("lenses")).toBe(true);
    expect(isSection("tutorials")).toBe(false);
    expect(isSection(undefined)).toBe(false);
  });

  it("builds the repo paths for manufacturers and items", () => {
    expect(manufacturerPath("lenses", "canon")).toBe("site/lenses/canon/index.md");
    expect(itemPath("cameras", "nikon", "fe")).toBe("site/cameras/nikon/fe.md");
  });
});

describe("slugify", () => {
  it.each([
    ["FE", "fe"],
    ["EF 24mm f/2.8", "ef-24mm-f2-8"],
    ["EF 28-80mm f/3.5-5.6 II", "ef-28-80mm-f3-5-5-6-ii"],
    ["Voigtländer", "voigtlander"],
    ["  Carl Zeiss Jena  ", "carl-zeiss-jena"],
    ["Hi-Matic AF2-M", "hi-matic-af2-m"],
  ])("turns %j into %j", (text, slug) => {
    expect(slugify(text)).toBe(slug);
  });
});

describe("isValidSlug", () => {
  it("accepts lowercase words joined by single hyphens", () => {
    expect(isValidSlug("ef-24mm-f2-8")).toBe(true);
    expect(isValidSlug("139")).toBe(true);
  });

  it("rejects anything else", () => {
    for (const slug of ["", "FE", "f2--8", "-fe", "fe-", "has space", "f/2"]) {
      expect(isValidSlug(slug)).toBe(false);
    }
  });
});

describe("alsoKnownAs", () => {
  it("is undefined without aliases", () => {
    expect(alsoKnownAs(undefined)).toBeUndefined();
    expect(alsoKnownAs([])).toBeUndefined();
    expect(alsoKnownAs([" "])).toBeUndefined();
  });

  it("lists one, two or more names", () => {
    expect(alsoKnownAs(["N55"])).toBe("Also known as N55");
    expect(alsoKnownAs(["N65", "N70"])).toBe("Also known as N65 and N70");
    expect(alsoKnownAs(["N60", "N65", "N70"])).toBe("Also known as N60, N65 and N70");
  });
});
