import { describe, it, expect } from "vitest";
import type { IndexedItem, IndexedManufacturer } from "@shared/contentIndex";
import { searchSection } from "./search";

const manufacturer = (section: IndexedManufacturer["section"], slug: string, name: string) => ({
  section,
  slug,
  name,
});

const item = (
  section: IndexedItem["section"],
  manufacturerSlug: string,
  manufacturerName: string,
  model: string,
  aliases: string[] = [],
): IndexedItem => ({
  section,
  manufacturerSlug,
  slug: model.toLowerCase(),
  manufacturer: manufacturerName,
  model,
  aliases,
  relatedArchives: [],
  relatedLinks: [],
});

const manufacturers = [
  manufacturer("cameras", "nikon", "Nikon"),
  manufacturer("cameras", "voigtlander", "Voigtländer"),
  manufacturer("cameras", "pentax", "Pentax"),
  manufacturer("lenses", "nikon", "Nikon"),
];

const items = [
  item("cameras", "nikon", "Nikon", "F55", ["N55"]),
  item("cameras", "nikon", "Nikon", "FE"),
  item("cameras", "voigtlander", "Voigtländer", "Bessa R"),
  item("lenses", "nikon", "Nikon", "Noct-Nikkor 58mm"),
];

const modelsIn = (groups: ReturnType<typeof searchSection>) =>
  groups.map((g) => [g.manufacturer.slug, g.items.map((i) => i.model)]);

describe("searchSection", () => {
  it("lists every manufacturer in the section with its items when there's no query", () => {
    expect(modelsIn(searchSection(manufacturers, items, "cameras", ""))).toEqual([
      ["nikon", ["F55", "FE"]],
      ["voigtlander", ["Bessa R"]],
      ["pentax", []],
    ]);
  });

  it("keeps to the chosen section", () => {
    expect(modelsIn(searchSection(manufacturers, items, "lenses", ""))).toEqual([
      ["nikon", ["Noct-Nikkor 58mm"]],
    ]);
  });

  it("matches models and aliases", () => {
    expect(modelsIn(searchSection(manufacturers, items, "cameras", "n55"))).toEqual([["nikon", ["F55"]]]);
    expect(modelsIn(searchSection(manufacturers, items, "cameras", "nikon fe"))).toEqual([["nikon", ["FE"]]]);
  });

  it("keeps all of a manufacturer's items when its name matches", () => {
    expect(modelsIn(searchSection(manufacturers, items, "cameras", "pentax"))).toEqual([["pentax", []]]);
    expect(modelsIn(searchSection(manufacturers, items, "cameras", "nikon"))).toEqual([["nikon", ["F55", "FE"]]]);
  });

  it("ignores accents and case", () => {
    expect(modelsIn(searchSection(manufacturers, items, "cameras", "VOIGTLANDER"))).toEqual([
      ["voigtlander", ["Bessa R"]],
    ]);
  });

  it("finds nothing when nothing matches", () => {
    expect(searchSection(manufacturers, items, "cameras", "leica")).toEqual([]);
  });
});
