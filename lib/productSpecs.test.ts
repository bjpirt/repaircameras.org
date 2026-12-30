import { describe, expect, it } from "vitest";
import { fitListSpecs, pickChecked, pickSpecs, specProblems } from "./productSpecs";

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

describe("specsChecked", () => {
  const specsChecked = { mounts: "none: fixed lens" };

  it("is only for blank specs the type can have", () => {
    expect(problems({ productType: "film-cameras", specsChecked })).toEqual([]);
    expect(problems({ productType: "film-cameras", mounts: ["nikon-f"], specsChecked })).toEqual([
      "specsChecked: mounts is filled in, so it can't say why it's blank",
    ]);
    expect(problems({ productType: "flashes", specsChecked: { ...specsChecked, maxAperture: "unsure: x" } })).toEqual([
      "specsChecked: flashes don't have mounts",
      "specsChecked: flashes don't have maxAperture",
    ]);
  });

  it("loses the notes on specs that are filled in", () => {
    const both = { ...specsChecked, film: "unsure: no box" };
    expect(pickChecked(both, { film: ["120"] })).toEqual(specsChecked);
    expect(pickChecked(specsChecked, { mounts: ["nikon-f"] })).toBeUndefined();
    expect(pickChecked(undefined, {})).toBeUndefined();
  });
});

describe("fitListSpecs", () => {
  const camera = { styles: ["tlr"], film: ["120"], mounts: ["nikon-f"] };

  it("keeps what the type can have", () => {
    expect(fitListSpecs("film-cameras", camera, vocabularies)).toEqual({ specs: camera, removed: [] });
  });

  it("takes off what another type has, naming it", () => {
    expect(fitListSpecs("lenses", camera, vocabularies)).toEqual({
      specs: { styles: [], film: [], mounts: ["nikon-f"] },
      removed: ["TLR", "120"],
    });
    expect(fitListSpecs("tools", camera, vocabularies).removed).toEqual(["TLR", "120", "Nikon F"]);
  });

  it("keeps a value the vocabularies don't have yet", () => {
    const specs = { styles: [], film: [], mounts: ["nikon-z"] };
    expect(fitListSpecs("lenses", specs, vocabularies)).toEqual({ specs, removed: [] });
  });
});

describe("pickSpecs", () => {
  it("takes only the specs a product has", () => {
    const product = { model: "X", productType: "lenses", mounts: ["nikon-f"], film: undefined };
    expect(pickSpecs(product)).toEqual({ mounts: ["nikon-f"] });
  });
});
