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
  makes: 179,
};
const show = async (props: { home: HomePage; publications: string[]; libraryUrl?: string }) => {
  document.body.innerHTML = await jsxToString(<HomeSections {...props} />);
};
const text = (selector: string) => document.querySelector(selector)?.textContent;

describe("HomeSections", () => {
  it("links to types, their styles, publications and the Library", async () => {
    await show({ home, publications: ["SPT Journal", "Camera Craftsman"], libraryUrl: "/library/" });
    expect([...document.querySelectorAll("a")].map((a) => a.getAttribute("href"))).toEqual([
      "/film-cameras/",
      "/search/?type=film-cameras&style=slr",
      "/publications/",
      "/library/",
    ]);
    expect(text(".typeCard .searchCount")).toBe("1,220 products");
    expect(text(".homeMore")).toContain("SPT Journal, Camera Craftsman");
  });

  it("leaves out what there's nothing of", async () => {
    await show({ home: home, publications: [] });
    expect(document.querySelectorAll("h2")).toHaveLength(1);
    expect(document.querySelectorAll(".homeMore a")).toHaveLength(0);
  });
});
