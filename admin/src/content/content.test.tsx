import { describe, it, expect, vi, afterEach } from "vitest";
import { render, screen } from "@testing-library/react";
import { ContentIndexProvider, useContentIndex } from "./ContentIndexContext";
import { NOTHING_TAKEN, takenSlugs } from "./takenSlugs";
import { slugErrors } from "./slugErrors";
import { testIndex } from "../test-utils";

afterEach(() => vi.unstubAllGlobals());

function IndexStatus() {
  const state = useContentIndex();
  if (state.status === "ready") return <p>{state.index.items.length} items</p>;
  return <p>{state.status === "error" ? state.message : "loading"}</p>;
}

describe("ContentIndexProvider", () => {
  it("loads the published index once", async () => {
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: () => Promise.resolve(testIndex()) });
    vi.stubGlobal("fetch", fetchMock);

    render(
      <ContentIndexProvider>
        <IndexStatus />
        <IndexStatus />
      </ContentIndexProvider>,
    );

    expect(await screen.findAllByText("4 items")).toHaveLength(2);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(fetchMock).toHaveBeenCalledWith("/admin/content-index.json");
  });

  it("explains when the index can't be loaded", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false, status: 404 }));

    render(
      <ContentIndexProvider>
        <IndexStatus />
      </ContentIndexProvider>,
    );

    expect(await screen.findByText("Couldn't load the list of site content (404)")).toBeInTheDocument();
  });
});

describe("takenSlugs", () => {
  it("collects the item and manufacturer addresses in a section", () => {
    expect(takenSlugs(testIndex(), "cameras")).toEqual({
      items: new Set(["nikon/fe", "nikon/f55", "pentax/mx"]),
      manufacturers: new Set(["nikon", "pentax"]),
      files: new Set(),
    });
  });

  it("treats nothing as taken before the index loads", () => {
    expect(takenSlugs(null, "lenses")).toBe(NOTHING_TAKEN);
  });
});

describe("slugErrors", () => {
  it("accepts a well-formed slug", () => {
    expect(slugErrors("Address", "tamron")).toEqual([]);
  });

  it("explains what's wrong", () => {
    expect(slugErrors("Address", "")).toEqual(["Address is required"]);
    expect(slugErrors("Address", "Tamron")).toEqual([
      "Address must be lowercase letters and numbers separated by hyphens",
    ]);
    expect(slugErrors("Address", "new")).toEqual(['Address can\'t be "new"']);
  });
});
