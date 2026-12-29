import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { jsxToString } from "jsx-async-runtime";
import type { BrowseFilter, BrowseSection } from "../lib/browse";
import type { ProductPage } from "../lib/catalog";
import { startListFilter } from "../lib/listFilter/listFilter";
import { ListFilters, ListSort } from "./ListFilters";
import { ProductSections } from "./ProductSections";

// The browse pages' components as rendered, with their script

const item = (id: string, second: number, film: string[], documents = 1) => ({
  second,
  page: {
    id,
    url: `/products/${id}/`,
    title: id,
    make: { id: id.split("/")[0] },
    product: { model: id.split("/")[1], film, mounts: [] },
    documents: Array(documents).fill("x"),
  } as unknown as ProductPage,
});
const sections: BrowseSection[] = [
  { title: "Nikon", url: "/film-cameras/nikon/", second: 1, products: [item("nikon/fm", 1, ["35mm"], 2), item("nikon/f2", 0, ["35mm"])] },
  { title: "Bronica", second: 0, products: [item("bronica/s2", 0, ["120", "220"], 0)] },
];
const filters: BrowseFilter[] = [
  { key: "make", heading: "Make", options: [{ value: "bronica", label: "Bronica", count: 1 }, { value: "nikon", label: "Nikon", count: 2 }] },
  { key: "film", heading: "Film", options: [{ value: "35mm", label: "35mm", count: 2 }, { value: "120", label: "120", count: 1 }] },
];

const open = async (address = "", shown = sections) => {
  window.history.replaceState(null, "", `/film-cameras/styles/slr/${address}`);
  document.body.innerHTML = await jsxToString(
    <div>
      <ListSort orders={["Most documented", "A–Z"]} />
      <p data-list-status></p>
      <ListFilters filters={filters} />
      <ProductSections sections={shown} name="model" filtered />
    </div>,
  );
};
const visible = () =>
  [...document.querySelectorAll<HTMLElement>("section:not([hidden]) li:not([hidden]) a")].map((a) => a.textContent);
const box = (value: string) => document.querySelector<HTMLInputElement>(`input[value="${value}"]`)!;
const status = () => document.querySelector("[data-list-status]")!.textContent;

beforeEach(() => open());
afterEach(() => vi.unstubAllGlobals());

describe("the browse pages before their script", () => {
  it("list everything, without controls that wouldn't work", () => {
    expect(visible()).toEqual(["fm", "f2", "s2"]);
    expect(document.querySelector<HTMLElement>("[data-list-filters]")!.hidden).toBe(true);
    expect(document.querySelector<HTMLElement>("[data-list-sort]")!.hidden).toBe(true);
  });

  it("show each product's documents, unless it has none", () => {
    expect(document.querySelector("li")!.textContent).toContain("2");
    expect(document.querySelector("[data-id='bronica/s2'] .searchCount")).toBeNull();
  });
});

describe("startListFilter", () => {
  it("shows the controls", () => {
    startListFilter();
    expect(document.querySelector<HTMLDetailsElement>("[data-list-filters]")).toMatchObject({ hidden: false, open: true });
    expect(document.querySelector<HTMLElement>("[data-list-sort]")!.hidden).toBe(false);
    expect(status()).toBe("");
  });

  it("filters the products, hiding makes with none left, and keeps it in the address", () => {
    startListFilter();
    box("120").click();
    expect(visible()).toEqual(["s2"]);
    expect(status()).toBe("Showing 1 of 3");
    expect(window.location.search).toBe("?film=120");
    // Nikon has none on 120 film; Bronica's still there to choose
    expect(box("nikon").closest("label")!.hidden).toBe(true);
    expect(box("bronica").closest("label")!.hidden).toBe(false);
    box("120").click();
    expect(visible()).toHaveLength(3);
    expect(window.location.search).toBe("");
  });

  it("sorts the other way, and back", () => {
    startListFilter();
    const [first, second] = document.querySelectorAll<HTMLButtonElement>("[data-list-sort] button");
    second.click();
    expect(visible()).toEqual(["s2", "f2", "fm"]);
    expect(second.getAttribute("aria-pressed")).toBe("true");
    expect(window.location.search).toBe("?sort=2");
    first.click();
    expect(visible()).toEqual(["fm", "f2", "s2"]);
  });

  it("opens as its address says", async () => {
    await open("?make=nikon&sort=2");
    startListFilter();
    expect(visible()).toEqual(["f2", "fm"]);
    expect(box("nikon").checked).toBe(true);
  });

  it("counts a product listed twice once", async () => {
    await open("?film=35mm", [...sections, { title: "Again", second: 2, products: [item("nikon/fm", 0, ["35mm"])] }]);
    startListFilter();
    expect(status()).toBe("Showing 2 of 3");
    expect(box("nikon").closest("label")!.querySelector(".searchCount")!.textContent).toBe("2");
  });

  it("folds the filters away on a phone", () => {
    vi.stubGlobal("matchMedia", () => ({ matches: true }));
    startListFilter();
    expect(document.querySelector<HTMLDetailsElement>("[data-list-filters]")!.open).toBe(false);
  });
});
