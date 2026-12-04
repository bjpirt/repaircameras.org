import { describe, it, expect } from "vitest";
import { parseFrontmatter } from "./frontmatter";
import { parseManufacturerPage, serializeManufacturerPage } from "./manufacturerPage";

const lensIndex = `---
tags: manufacturers
layout: manufacturerIndex.11ty.tsx
manufacturer: Canon
itemCollection: lenses
itemLabel: Lens
---
`;

describe("parseManufacturerPage", () => {
  it("reads the name and keeps the rest of the frontmatter", () => {
    expect(parseManufacturerPage(lensIndex)).toEqual({
      name: "Canon",
      body: "",
      otherFrontmatter: {
        tags: "manufacturers",
        layout: "manufacturerIndex.11ty.tsx",
        itemCollection: "lenses",
        itemLabel: "Lens",
      },
    });
  });

  it("throws without a name", () => {
    expect(() => parseManufacturerPage("---\ntags: manufacturers\n---\n")).toThrow(
      "Manufacturer name is required",
    );
  });
});

describe("serializeManufacturerPage", () => {
  it("writes a renamed lens manufacturer without losing its settings", () => {
    const page = { ...parseManufacturerPage(lensIndex), name: "Canon Inc." };
    expect(parseFrontmatter(serializeManufacturerPage(page, "lenses")).attributes).toEqual({
      tags: "manufacturers",
      layout: "manufacturerIndex.11ty.tsx",
      itemCollection: "lenses",
      itemLabel: "Lens",
      manufacturer: "Canon Inc.",
    });
  });

  it("gives a new camera manufacturer the camera index settings", () => {
    const page = { name: "Pentax", body: "", otherFrontmatter: {} };
    expect(parseFrontmatter(serializeManufacturerPage(page, "cameras")).attributes).toEqual({
      tags: "manufacturers",
      layout: "manufacturerIndex.11ty.tsx",
      manufacturer: "Pentax",
    });
  });

  it("points a new lens manufacturer at the lenses collection", () => {
    const page = { name: "Tamron", body: "", otherFrontmatter: {} };
    expect(parseFrontmatter(serializeManufacturerPage(page, "lenses")).attributes).toMatchObject({
      itemCollection: "lenses",
      itemLabel: "Lens",
    });
  });
});
