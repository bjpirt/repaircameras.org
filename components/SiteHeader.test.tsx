import { describe, expect, it } from "vitest";
import { jsxToString } from "jsx-async-runtime";
import { SiteHeader } from "./SiteHeader";

const show = async (url: string) => {
  document.body.innerHTML = await jsxToString(<SiteHeader url={url} />);
};
const current = () => [...document.querySelectorAll("[aria-current]")].map((a) => a.textContent!.trim());

describe("SiteHeader", () => {
  it("links to the home page and the ways in", async () => {
    await show("/products/nikon/");
    expect([...document.querySelectorAll("a")].map((a) => a.getAttribute("href"))).toEqual([
      "/",
      "/#browse",
      "/products/",
      "/publications/",
      "/library/",
      "/contributing/",
    ]);
    expect(document.querySelector(".siteName")!.textContent).toContain("Repair Cameras");
    expect(current()).toEqual([]);
  });

  it("marks the page it's on", async () => {
    await show("/library/");
    expect(current()).toEqual(["Library"]);
  });

  it("has a search box, except on pages with their own", async () => {
    await show("/library/");
    expect(document.querySelector("form")).not.toBeNull();
    for (const url of ["/", "/404.html"]) {
      await show(url);
      expect(document.querySelector("form")).toBeNull();
    }
  });
});
