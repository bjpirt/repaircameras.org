import { describe, expect, it } from "vitest";
import { jsxToString } from "jsx-async-runtime";
import type { HomePage } from "../lib/homePage";
import { HomeSections } from "./HomeSections";

const home: HomePage = {
  documents: 3,
  products: 1220,
  types: [
    {
      label: "Film cameras",
      url: "/film-cameras/",
      count: 1220,
      links: [{ label: "SLR", url: "/search/?type=film-cameras&style=slr", count: 9 }],
    },
  ],
  makes: [{ label: "Nikon", url: "/products/nikon/", count: 1 }],
  allMakes: { url: "/products/", count: 179 },
};
const show = async (props: { home: HomePage; publications: string[]; libraryUrl?: string; publicationsCover?: string; libraryCover?: string }) => {
  document.body.innerHTML = await jsxToString(<HomeSections {...props} />);
};
const text = (selector: string) => document.querySelector(selector)?.textContent;

describe("HomeSections", () => {
  it("links to types, their styles, makes, publications and the Library", async () => {
    await show({ home, publications: ["SPT Journal", "Camera Craftsman"], libraryUrl: "/library/" });
    expect([...document.querySelectorAll("a")].map((a) => a.getAttribute("href"))).toEqual([
      "/film-cameras/",
      "/search/?type=film-cameras&style=slr",
      "/products/",
      "/products/nikon/",
      "/publications/",
      "/library/",
    ]);
    expect(text(".typeCard .searchCount")).toBe("1,220 products");
    expect(text(".makeCards .searchCount")).toBe("1 document");
    expect(text(".makeAll")).toBe("All 179 makes A–Z");
    expect(text(".homeMore")).toContain("SPT Journal, Camera Craftsman");
  });

  it("shows a cover beside the publications and the Library, if it has them", async () => {
    await show({
      home,
      publications: ["SPT Journal"],
      libraryUrl: "/library/",
      publicationsCover: "/img/ia/spt.webp",
      libraryCover: "/img/ia/lenses.webp",
    });
    const covers = [...document.querySelectorAll(".homeMore img")];
    expect(covers.map((img) => [img.getAttribute("src"), img.getAttribute("alt")])).toEqual([
      ["/img/ia/spt.webp", ""],
      ["/img/ia/lenses.webp", ""],
    ]);
    await show({ home, publications: ["SPT Journal"], libraryUrl: "/library/" });
    expect(document.querySelector(".homeMore img")).toBeNull();
  });

  it("leaves out what there's nothing of", async () => {
    await show({ home: { ...home, makes: [] }, publications: [] });
    expect(document.querySelectorAll("h2")).toHaveLength(1);
    expect(document.querySelectorAll(".homeMore a")).toHaveLength(0);
  });
});
