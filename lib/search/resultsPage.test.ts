import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { showResults } from "./resultsPage";
import { createSearcher } from "./search";
import { testIndex } from "./testIndex";

let root: HTMLElement;
const open = (address: string, index = testIndex()) => {
  window.history.replaceState(null, "", `/search/${address}`);
  root = document.createElement("div");
  document.body.replaceChildren(root);
  showResults(root, index, createSearcher(index));
};
const section = (kind: string) => root.querySelector<HTMLElement>(`[data-kind=${kind}]`);
const links = (kind: string) => [...(section(kind)?.querySelectorAll("a") ?? [])].map((a) => a.getAttribute("href"));
const box = (name: string, value: string) =>
  root.querySelector<HTMLInputElement>(`input[name="${name}"][value="${value}"]`)!;
const button = (text: RegExp) => [...root.querySelectorAll("button")].find((b) => text.test(b.textContent!));

beforeEach(() => window.history.replaceState(null, "", "/"));
afterEach(() => vi.unstubAllGlobals());

describe("the results page", () => {
  it("shows makes, products and documents for the address's query", () => {
    open("?q=nikon");
    expect(root.querySelector("h2")!.textContent).toBe("Results for “nikon”");
    expect(root.querySelector("[role=status]")!.textContent).toBe("8 results");
    expect(links("makes")).toEqual(["/products/nikon/"]);
    expect(links("products")).toContain("/products/nikon/f3/");
    expect(section("documents")!.textContent).toContain("Repairing SLRsArticle · Ed Romney");
  });

  it("shows a document's thumbnail, or the placeholder", () => {
    open("?q=nikon+f3");
    const images = [...root.querySelectorAll("img")].map((i) => i.getAttribute("src"));
    expect(images).toContain("/img/f3.webp");
    expect(images).toContain("/static/img/file-placeholder.svg");
  });

  it("shows a query as text, never as HTML", () => {
    open(`?q=${encodeURIComponent("<img src=x>")}`);
    expect(root.querySelector("h2")!.textContent).toBe("Results for “<img src=x>”");
    expect(root.querySelector("h2 img")).toBeNull();
  });

  it("narrows with a filter, keeping it in the address and the focus on it", () => {
    open("?q=nikon");
    box("type", "lenses").focus();
    box("type", "lenses").click();
    expect(window.location.search).toBe("?q=nikon&type=lenses");
    expect(links("products")).toHaveLength(2);
    expect(section("documents")).toBeNull();
    expect(box("type", "lenses").checked).toBe(true);
    expect(document.activeElement).toBe(box("type", "lenses"));
    box("type", "lenses").click();
    expect(window.location.search).toBe("?q=nikon");
  });

  it("shows only products, and clears filters", () => {
    open("?q=nikon&type=lenses");
    box("show", "products").click();
    expect(window.location.search).toBe("?q=nikon&show=products&type=lenses");
    button(/Clear/)!.click();
    expect(window.location.search).toBe("?q=nikon&show=products");
    expect(button(/Clear/)).toBeUndefined();
  });

  it("shows more products on request, moving to the first of them", () => {
    const index = testIndex();
    for (let i = 1; i <= 12; i++) index.products.push({ id: `canon/t${i}`, make: 1, model: `T${i}`, type: "lenses" });
    open("?q=canon", index);
    expect(links("products")).toHaveLength(10);
    button(/^Show 3 more$/)!.click();
    expect(links("products")).toHaveLength(13);
    expect(document.activeElement).toBe(section("products")!.querySelectorAll("a")[10]);
    expect(button(/more/)).toBeUndefined();
  });

  it("explains finding nothing, and similar spellings", () => {
    open("?q=zzzz");
    expect(root.textContent).toContain("Nothing found.");
    open("?q=voightlander");
    expect(root.textContent).toContain("Nothing matches exactly");
    expect(links("products")).toEqual(["/products/voigtlander/brillant/"]);
  });

  it("folds the filters away on a phone, and leaves them as the reader has them", () => {
    open("?q=nikon");
    expect(root.querySelector("details")!.open).toBe(true);
    vi.stubGlobal("matchMedia", () => ({ matches: true }));
    open("?q=nikon");
    expect(root.querySelector("details")!.open).toBe(false);
    root.querySelector("details")!.open = true;
    box("type", "lenses").click();
    expect(root.querySelector("details")!.open).toBe(true);
  });

  it("folds each filter under its heading until it's used", () => {
    const opened = () =>
      [...root.querySelectorAll<HTMLDetailsElement>("[data-group]")].filter((g) => g.open).map((g) => g.dataset.group);
    const fold = (key: string) => root.querySelector<HTMLDetailsElement>(`[data-group=${key}]`)!;
    open("");
    expect(opened()).toEqual([]);
    open("?type=film-cameras");
    expect(opened()).toEqual(["type"]);

    // They stay as they're left when another is used
    fold("make").open = true;
    fold("type").open = false;
    box("make", "nikon").click();
    expect(opened()).toEqual(["make"]);
    box("make", "nikon").click();
    expect(opened()).toEqual(["make"]);
    button(/Clear/)!.click();
    expect(opened()).toEqual([]);
  });

  it("offers products or documents until a style, film or mount leaves only products", () => {
    open("?type=film-cameras");
    expect(box("show", "documents")).not.toBeNull();
    box("style", "slr").click();
    expect(box("show", "documents")).toBeNull();
    expect(section("documents")).toBeNull();
    expect(links("products")).toHaveLength(3);
  });

  it("heads a style's results with its title, and sorts them", () => {
    open("?type=lenses");
    const select = () => root.querySelector("select")!;
    expect([...select().options].map((o) => o.textContent)).toEqual(["Most documented", "A–Z", "Focal length"]);
    select().focus();
    select().value = "focal-length";
    select().dispatchEvent(new Event("change", { bubbles: true }));
    expect(window.location.search).toBe("?type=lenses&sort=focal-length");
    expect(links("products")).toEqual(["/products/nikon/nikkor-50mm-f-1-4/", "/products/nikon/nikkor-105mm-f-3-5/"]);
    expect(document.activeElement).toBe(select());

    open("?type=film-cameras&style=tlr");
    expect(root.querySelector("h2")!.textContent).toBe("Twin-lens reflex cameras");
    expect(root.textContent).toContain("Two lenses");
    expect(document.title).toBe("Repair Cameras | Twin-lens reflex cameras");
  });

  it("offers everything to filter with no query", () => {
    open("");
    expect(root.querySelector("h2")!.textContent).toBe("Search");
    expect(links("products")).toHaveLength(7);
  });
});
