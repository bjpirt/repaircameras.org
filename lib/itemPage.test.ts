import { describe, it, expect } from "vitest";
import { parseFrontmatter } from "./frontmatter";
import { parseItemPage, serializeItemPage } from "./itemPage";
import { ItemPageSchema } from "./types/itemPage";

const lensPage = `---
layout: item.11ty.tsx
tags:
  - lenses
manufacturer: Canon
model: EF 24mm f/2.8
relatedFiles:
relatedLinks:
relatedArchives:
  - canon-ef-24mm-f-2-8-parts-list
---
`;

const pageWithAliases = `---
layout: item.11ty.tsx
tags:
  - cameras
manufacturer: Nikon
model: F55
relatedArchives:
  - nikon-f55-service-manual
aliases:
  - N55
customField: kept by hand
---

An entry-level SLR.
`;

describe("parseItemPage", () => {
  it("reads the managed fields and body", () => {
    const page = parseItemPage(pageWithAliases);
    expect(page).toMatchObject({
      manufacturer: "Nikon",
      model: "F55",
      body: "An entry-level SLR.",
      relatedArchives: ["nikon-f55-service-manual"],
      aliases: ["N55"],
      relatedLinks: [],
      troubleshooting: [],
    });
  });

  it("keeps frontmatter it doesn't manage", () => {
    expect(parseItemPage(pageWithAliases).otherFrontmatter).toEqual({
      layout: "item.11ty.tsx",
      tags: ["cameras"],
      customField: "kept by hand",
    });
  });

  it("treats empty YAML lists as empty arrays", () => {
    expect(parseItemPage(lensPage).relatedLinks).toEqual([]);
  });

  it("drops an empty legacy relatedFiles list", () => {
    const saved = serializeItemPage(parseItemPage(lensPage), "lenses");
    expect(parseFrontmatter(saved).attributes).not.toHaveProperty("relatedFiles");
  });

  it("refuses a page that still lists local files", () => {
    expect(() =>
      parseItemPage("---\nmanufacturer: Nikon\nmodel: FE\nrelatedFiles:\n  - nikon/fe-manual\n---\n"),
    ).toThrow("lists local files under relatedFiles");
  });

  it("reads a numeric model as text", () => {
    const page = parseItemPage("---\nmanufacturer: Contax\nmodel: 139\n---\n");
    expect(page.model).toBe("139");
  });

  it("throws when a required field is missing", () => {
    expect(() => parseItemPage("---\nmodel: FE\n---\n")).toThrow("Manufacturer is required");
  });
});

describe("serializeItemPage", () => {
  it("keeps a lens page's tags when saved", () => {
    const saved = serializeItemPage(parseItemPage(lensPage), "lenses");
    expect(parseFrontmatter(saved).attributes.tags).toEqual(["lenses"]);
  });

  it("round-trips aliases and frontmatter it doesn't manage", () => {
    const saved = parseFrontmatter(serializeItemPage(parseItemPage(pageWithAliases), "cameras"));
    expect(saved.attributes).toMatchObject({
      layout: "item.11ty.tsx",
      tags: ["cameras"],
      aliases: ["N55"],
      customField: "kept by hand",
    });
    expect(saved.body).toBe("An entry-level SLR.");
  });

  it("gives a new page the layout and tags for its section", () => {
    const page = ItemPageSchema.parse({
      manufacturer: "Sigma",
      model: "15mm f/2.8",
      body: "",
      relatedLinks: [],
      troubleshooting: [],
    });

    expect(parseFrontmatter(serializeItemPage(page, "lenses")).attributes).toMatchObject({
      layout: "item.11ty.tsx",
      tags: ["lenses"],
    });
    expect(parseFrontmatter(serializeItemPage(page, "cameras")).attributes.tags).toEqual([
      "cameras",
    ]);
  });

  it("writes a numeric model back as text so it reads the same", () => {
    const saved = serializeItemPage(parseItemPage("---\nmanufacturer: Contax\nmodel: 139\n---\n"), "cameras");
    expect(parseFrontmatter(saved).attributes.model).toBe("139");
  });

  it("puts layout and tags first, then the managed fields", () => {
    const saved = serializeItemPage(parseItemPage(lensPage), "lenses");
    expect(Object.keys(parseFrontmatter(saved).attributes)).toEqual([
      "layout",
      "tags",
      "manufacturer",
      "model",
      "relatedArchives",
    ]);
  });
});
