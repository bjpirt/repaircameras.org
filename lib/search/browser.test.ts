import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { testIndex } from "./testIndex";

const settle = () => new Promise((done) => setTimeout(done));
const page = (results: boolean) => {
  document.body.innerHTML = `<form class="searchBox"><input id="search" name="q"></form>${
    results ? "<div data-search-results></div>" : ""
  }`;
};
const fetched = vi.fn();
const start = async () => {
  // Loaded afresh, as on each page
  vi.resetModules();
  (await import("./browser")).start();
  await settle();
};

beforeEach(() => {
  fetched.mockReset().mockResolvedValue({ ok: true, json: async () => testIndex() });
  vi.stubGlobal("fetch", fetched);
});
afterEach(() => {
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

describe("the search script", () => {
  it("downloads nothing until the box is used", async () => {
    page(false);
    await start();
    expect(fetched).not.toHaveBeenCalled();
    document.querySelector("input")!.focus();
    expect(fetched).toHaveBeenCalledExactlyOnceWith("/search/index.json");
  });

  it("shows the results on the search page, with the query in the box", async () => {
    window.history.replaceState(null, "", "/search/?q=nikon+f3");
    page(true);
    await start();
    expect(document.querySelector("input")!.value).toBe("nikon f3");
    expect(document.querySelector("h1")!.textContent).toBe("Results for “nikon f3”");
  });

  it("says when the index can't be loaded", async () => {
    fetched.mockResolvedValue({ ok: false, status: 404 });
    page(true);
    await start();
    expect(document.querySelector("[data-search-results]")!.textContent).toContain("couldn't be loaded");
  });

  it("does nothing on a page with no search box", async () => {
    document.body.innerHTML = "";
    await start();
    expect(fetched).not.toHaveBeenCalled();
  });
});
