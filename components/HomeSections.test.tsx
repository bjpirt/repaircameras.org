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
  mostDocumented: [{ label: "Nikon F", url: "/products/nikon/f/", count: 7 }],
};
const show = async (props: { home: HomePage; publications: string[]; libraryUrl?: string }) => {
  document.body.innerHTML = await jsxToString(<HomeSections {...props} />);
};
const text = (selector: string) => document.querySelector(selector)?.textContent;

describe("HomeSections", () => {
  it("links to types, their styles, makes, products, publications and the Library", async () => {
    await show({ home, publications: ["SPT Journal", "Camera Craftsman"], libraryUrl: "/library/" });
    expect([...document.querySelectorAll("a")].map((a) => a.getAttribute("href"))).toEqual([
      "/film-cameras/",
      "/search/?type=film-cameras&style=slr",
      "/products/",
      "/products/nikon/",
      "/products/nikon/f/",
      "/publications/",
      "/library/",
    ]);
    expect(text(".typeCard .searchCount")).toBe("1,220 products");
    expect(text(".makeCards .searchCount")).toBe("1 document");
    expect(text(".makeAll")).toBe("All 179 makes A–Z");
    expect(text(".homeMore")).toContain("SPT Journal, Camera Craftsman");
  });

  it("leaves out what there's nothing of", async () => {
    await show({ home: { ...home, makes: [], mostDocumented: [] }, publications: [] });
    expect(document.querySelectorAll("h2")).toHaveLength(1);
    expect(document.querySelectorAll(".homeMore a")).toHaveLength(0);
  });
});
