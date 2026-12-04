import { describe, it, expect } from "vitest";
import {
  buildAndValidate,
  createInitialState,
  manufacturerEditorReducer,
  type ManufacturerEditorAction,
  type ManufacturerEditorState,
} from "./manufacturerEditorReducer";
import { NOTHING_TAKEN } from "../content/takenSlugs";

const apply = (state: ManufacturerEditorState, ...actions: ManufacturerEditorAction[]) =>
  actions.reduce(manufacturerEditorReducer, state);

const loaded = apply(createInitialState("lenses", "canon"), {
  type: "LOAD_PAGE",
  page: { name: "Canon", body: "", otherFrontmatter: { itemCollection: "lenses" } },
});

describe("manufacturerEditorReducer", () => {
  it("LOAD_PAGE remembers the saved name so a rename can be spotted", () => {
    expect(loaded).toMatchObject({ name: "Canon", savedName: "Canon", loading: false, isDirty: false });
  });

  it("suggests a new manufacturer's address from its name", () => {
    const state = apply(createInitialState("cameras", null), { type: "SET_NAME", name: "Carl Zeiss Jena" });
    expect(state.slug).toBe("carl-zeiss-jena");
  });

  it("stops suggesting once the contributor types their own address", () => {
    const state = apply(
      createInitialState("cameras", null),
      { type: "SET_SLUG", slug: "zeiss" },
      { type: "SET_NAME", name: "Carl Zeiss Jena" },
    );
    expect(state.slug).toBe("zeiss");
  });

  it("never changes an existing manufacturer's address", () => {
    expect(apply(loaded, { type: "SET_NAME", name: "Canon Inc." }).slug).toBe("canon");
  });

  it("SAVE_SUCCESS records the new name as saved", () => {
    const renamed = apply(loaded, { type: "SET_NAME", name: "Canon Inc." }, { type: "SAVE_START" });
    const saved = manufacturerEditorReducer(renamed, {
      type: "SAVE_SUCCESS",
      saved: { name: "Canon Inc.", body: "", otherFrontmatter: {} },
    });
    expect(saved).toMatchObject({ savedName: "Canon Inc.", isDirty: false, saving: false, saveSuccess: true });
  });
});

describe("buildAndValidate", () => {
  it("returns the page, keeping its other settings", () => {
    const result = buildAndValidate(apply(loaded, { type: "SET_BODY", body: "Japanese maker." }), NOTHING_TAKEN);
    expect(result).toEqual({
      page: { name: "Canon", body: "Japanese maker.", otherFrontmatter: { itemCollection: "lenses" } },
    });
  });

  it("requires a name", () => {
    expect(buildAndValidate(apply(loaded, { type: "SET_NAME", name: " " }), NOTHING_TAKEN)).toEqual({
      errors: ["Manufacturer name is required"],
    });
  });

  it("requires a free, well-formed address for a new manufacturer", () => {
    const state = apply(createInitialState("cameras", null), { type: "SET_NAME", name: "Nikon" });
    const taken = { items: new Set<string>(), manufacturers: new Set(["nikon"]), files: new Set<string>() };

    expect(buildAndValidate(state, taken)).toEqual({ errors: ['There\'s already a manufacturer at "nikon"'] });
    expect(buildAndValidate({ ...state, slug: "Nikon Corp" }, NOTHING_TAKEN)).toEqual({
      errors: ["Address must be lowercase letters and numbers separated by hyphens"],
    });
  });
});
