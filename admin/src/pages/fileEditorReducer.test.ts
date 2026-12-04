import { describe, it, expect } from "vitest";
import {
  buildAndValidate,
  createInitialState,
  fileEditorReducer,
  isWaitingForUpload,
  pagesListingFile,
  type FileEditorAction,
  type FileEditorState,
} from "./fileEditorReducer";

const fe = { section: "cameras" as const, manufacturerSlug: "nikon", slug: "fe" };
const fm = { section: "cameras" as const, manufacturerSlug: "nikon", slug: "fm" };

const apply = (state: FileEditorState, ...actions: FileEditorAction[]) => actions.reduce(fileEditorReducer, state);

const loaded = apply(createInitialState("fe-manual"), {
  type: "LOAD_ENTRY",
  entry: { identifier: "item", file: "fe.pdf", title: "FE Manual", size: 100, publication: "spt-journal", date: "1980-01" },
});

describe("fileEditorReducer", () => {
  it("LOAD_ENTRY fills in the fields", () => {
    expect(loaded.fields).toEqual({
      identifier: "item",
      file: "fe.pdf",
      title: "FE Manual",
      description: "",
      publication: "spt-journal",
      date: "1980-01",
      issue: "",
    });
    expect(loaded).toMatchObject({ size: 100, loading: false, isDirty: false });
  });

  it("fills in where an uploaded file lives from its lookup", () => {
    const state = apply(loaded, {
      type: "LOOKUP_FOUND",
      entry: { identifier: "uploaded", file: "uploaded.pdf", title: "Ignored", size: 555 },
    });
    expect(state.fields).toMatchObject({ identifier: "uploaded", file: "uploaded.pdf", title: "FE Manual" });
    expect(state).toMatchObject({ size: 555, isDirty: true });
  });

  it("queues pages to list the file on and take it off", () => {
    const state = apply(loaded, { type: "ATTACH", item: fe }, { type: "DETACH", item: fm });
    expect(state.attach).toEqual([fe]);
    expect(state.detach).toEqual([fm]);
    expect(pagesListingFile([fm], state)).toEqual([fe]);
  });

  it("cancels a queued change instead of queueing its opposite", () => {
    expect(apply(loaded, { type: "ATTACH", item: fe }, { type: "DETACH", item: fe })).toMatchObject({ attach: [], detach: [] });
    expect(apply(loaded, { type: "DETACH", item: fe }, { type: "ATTACH", item: fe })).toMatchObject({ attach: [], detach: [] });
  });

  it("SAVE_SUCCESS clears the queued changes", () => {
    const state = apply(loaded, { type: "ATTACH", item: fe }, { type: "SAVE_START" }, { type: "SAVE_SUCCESS" });
    expect(state).toMatchObject({ attach: [], detach: [], saving: false, isDirty: false, saveSuccess: true });
  });
});

describe("buildAndValidate", () => {
  it("returns the entry with blank optional fields left out", () => {
    expect(buildAndValidate(apply(loaded, { type: "SET_FIELD", field: "date", value: " " }))).toEqual({
      entry: { identifier: "item", file: "fe.pdf", title: "FE Manual", size: 100, publication: "spt-journal" },
    });
  });

  it("requires a title and a well-formed date", () => {
    const state = apply(
      loaded,
      { type: "SET_FIELD", field: "title", value: "" },
      { type: "SET_FIELD", field: "date", value: "Jan 1980" },
    );
    expect(buildAndValidate(state)).toEqual({ errors: ["Title is required", "Date must be YYYY or YYYY-MM"] });
  });

  it("can save an entry that's still waiting for its upload", () => {
    const state = apply(loaded, { type: "SET_FIELD", field: "identifier", value: "" });
    expect(isWaitingForUpload(state)).toBe(true);
    expect("entry" in buildAndValidate(state)).toBe(true);
  });
});
