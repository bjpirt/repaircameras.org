import { beforeEach, afterEach, describe, expect, it, vi } from "vitest";
import { createSearcher } from "./search";
import { addSuggestions } from "./suggestions";
import { testIndex } from "./testIndex";

const index = testIndex();
const load = vi.fn(async () => ({ index, searcher: createSearcher(index) }));
const assign = vi.fn();
let form: HTMLFormElement;
let input: HTMLInputElement;

const settle = () => new Promise((done) => setTimeout(done));
const type = async (text: string) => {
  input.focus();
  input.value = text;
  input.dispatchEvent(new Event("input", { bubbles: true }));
  await settle();
};
const press = (key: string) => input.dispatchEvent(new KeyboardEvent("keydown", { key, cancelable: true, bubbles: true }));
const panel = () => form.querySelector<HTMLElement>("[role=listbox]")!;
const options = () => [...panel().querySelectorAll("a")];
const selected = () => options().find((o) => o.getAttribute("aria-selected") === "true");
const submit = async () => {
  const event = new Event("submit", { cancelable: true });
  form.dispatchEvent(event);
  await settle();
  return event;
};

beforeEach(() => {
  load.mockClear();
  assign.mockClear();
  vi.stubGlobal("location", { assign });
  document.body.innerHTML = `<form class="searchBox"><input id="search" name="q"><button>Search</button></form>`;
  form = document.querySelector("form")!;
  input = document.querySelector("input")!;
  addSuggestions(form, load);
});
afterEach(() => vi.unstubAllGlobals());

describe("suggestions", () => {
  it("loads the index only once the box is used", () => {
    expect(load).not.toHaveBeenCalled();
    input.focus();
    expect(load).toHaveBeenCalled();
  });

  it("suggests makes, products and documents, then all the results", async () => {
    await type("nikon");
    expect(input.getAttribute("aria-expanded")).toBe("true");
    expect(options()[0].getAttribute("href")).toBe("/products/nikon/");
    expect(options().map((o) => o.getAttribute("href"))).toContain("/files/nikon-f3-service-manual/");
    expect(options().at(-1)!.getAttribute("href")).toBe("/search/?q=nikon");
  });

  it("says when nothing is found, and closes when the box is emptied", async () => {
    await type("zzzz");
    expect(panel().textContent).toBe("Nothing found");
    await type("");
    expect(panel().hidden).toBe(true);
  });

  it("shows what was typed as text, never as HTML", async () => {
    const evil = testIndex();
    evil.products[1].model = "F3<img src=x>";
    load.mockResolvedValueOnce({ index: evil, searcher: createSearcher(evil) });
    load.mockResolvedValueOnce({ index: evil, searcher: createSearcher(evil) });
    await type("nikon f3");
    expect(panel().textContent).toContain("F3<img src=x>");
    expect(panel().querySelector("img")).toBeNull();
  });

  it("moves through them with the arrow keys, round the ends", async () => {
    await type("nikon f3");
    press("ArrowDown");
    expect(selected()).toBe(options()[0]);
    expect(input.getAttribute("aria-activedescendant")).toBe(options()[0].id);
    press("ArrowUp");
    expect(selected()).toBe(options().at(-1));
    press("ArrowDown");
    expect(selected()).toBe(options()[0]);
  });

  it("opens the selected one on Enter", async () => {
    await type("nikon f3");
    press("ArrowDown");
    const clicked = vi.fn((event: Event) => event.preventDefault());
    options()[0].addEventListener("click", clicked);
    press("Enter");
    expect(clicked).toHaveBeenCalledOnce();
  });

  it("closes on Escape, and when the box is left", async () => {
    await type("nikon");
    press("Escape");
    expect(panel().hidden).toBe(true);
    await type("nikon");
    expect(panel().hidden).toBe(false);
    input.blur();
    expect(panel().hidden).toBe(true);
  });
});

describe("submitting", () => {
  it("opens a product named in full", async () => {
    input.value = "nikon f3";
    await submit();
    expect(assign).toHaveBeenCalledWith("/products/nikon/f3/");
  });

  it("opens the results for anything else", async () => {
    input.value = "nikon & canon";
    await submit();
    expect(assign).toHaveBeenCalledWith("/search/?q=nikon%20%26%20canon");
  });

  it("opens the results when the index can't be loaded", async () => {
    load.mockRejectedValueOnce(new Error("offline"));
    input.value = "nikon f3";
    await submit();
    expect(assign).toHaveBeenCalledWith("/search/?q=nikon%20f3");
  });

  it("is left to the browser with nothing typed", async () => {
    expect((await submit()).defaultPrevented).toBe(false);
  });
});
