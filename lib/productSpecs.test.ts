import { describe, expect, it } from "vitest";
import { pickSpecs, specProblems } from "./productSpecs";

const vocabularies = {
  styles: [
    { productType: "film-cameras", styles: [{ slug: "tlr", label: "TLR", title: "TLRs", description: "Two lenses" }] },
    { productType: "lenses", styles: [{ slug: "zoom", label: "Zoom", title: "Zooms", description: "They zoom" }] },
  ],
  film: [
    { slug: "120", label: "120", productTypes: ["film-cameras"] },
    { slug: "super-8", label: "Super 8", productTypes: ["cine-cameras"] },
  ],
  mounts: [{ slug: "nikon-f", label: "Nikon F" }],
};
const problems = (product: Parameters<typeof specProblems>[0]) => specProblems(product, vocabularies);

describe("specProblems", () => {
  it("accepts a product with none, and values its type can have", () => {
    expect(problems({ productType: "tools" })).toEqual([]);
    expect(problems({ productType: "film-cameras", styles: ["tlr"], film: ["120"] })).toEqual([]);
    expect(
      problems({
        productType: "lenses",
        styles: ["zoom"],
        mounts: ["nikon-f"],
        focalLength: { min: 70, max: 210 },
        maxAperture: 4,
      }),
    ).toEqual([]);
  });

  it("refuses another type's styles, film, mounts and lens fields", () => {
    expect(problems({ productType: "film-cameras", styles: ["zoom"], film: ["super-8"], maxAperture: 2 })).toEqual([
      "styles: zoom isn't one for film-cameras",
      "film: super-8 isn't one for film-cameras",
      "maxAperture: only lenses have one",
    ]);
    expect(problems({ productType: "flashes", mounts: ["nikon-f"] })).toEqual(["mounts: nikon-f isn't one for flashes"]);
  });

  it("refuses unknown and repeated values", () => {
    expect(problems({ productType: "lenses", mounts: ["nikon-z", "nikon-f", "nikon-f"] })).toEqual([
      "mounts: nikon-z isn't one for lenses",
      "mounts: nikon-f is listed twice",
    ]);
  });
});

describe("pickSpecs", () => {
  it("takes only the specs a product has", () => {
    const product = { model: "X", productType: "lenses", mounts: ["nikon-f"], film: undefined };
    expect(pickSpecs(product)).toEqual({ mounts: ["nikon-f"] });
  });
});
