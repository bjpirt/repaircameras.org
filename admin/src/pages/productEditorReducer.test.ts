import { describe, it, expect } from "vitest";
import { buildAndValidate, createInitialState, productEditorReducer, type ProductEditorAction } from "./productEditorReducer";

const loaded = () =>
  productEditorReducer(createInitialState(), {
    type: "LOAD",
    product: { model: "FE", productType: "film-cameras", aliases: [], relatedLinks: ["a"], troubleshooting: [], body: "" },
  });
const apply = (...actions: ProductEditorAction[]) => actions.reduce(productEditorReducer, loaded());

describe("productEditorReducer", () => {
  it("loads clean and marks edits", () => {
    expect(loaded().isDirty).toBe(false);
    expect(apply({ type: "SET_FIELD", field: "model", value: "FE2" })).toMatchObject({ model: "FE2", isDirty: true });
  });

  it("ignores blank and repeated aliases and links", () => {
    const state = apply(
      { type: "ADD_ALIAS", alias: " " },
      { type: "ADD_ALIAS", alias: "FE Black" },
      { type: "ADD_ALIAS", alias: "FE Black" },
      { type: "ADD_RELATED_LINK", linkId: "a" },
    );
    expect(state.aliases).toEqual(["FE Black"]);
    expect(state.relatedLinks).toEqual(["a"]);
  });

  it("edits troubleshooting entries", () => {
    const state = apply(
      { type: "ADD_TROUBLESHOOTING" },
      { type: "UPDATE_TROUBLESHOOTING", index: 0, field: "symptom", value: "Dead" },
    );
    expect(state.troubleshooting).toEqual([{ symptom: "Dead", cause: "", solution: "" }]);
    expect(apply({ type: "ADD_TROUBLESHOOTING" }, { type: "REMOVE_TROUBLESHOOTING", index: 0 }).troubleshooting).toEqual([]);
  });

  it("keeps links created by a save", () => {
    const state = apply({ type: "ADD_NEW_LINK" }, {
      type: "SAVE_SUCCESS",
      saved: { model: "FE", productType: "film-cameras", aliases: [], relatedLinks: ["a", "b"], troubleshooting: [], body: "" },
    });
    expect(state).toMatchObject({ relatedLinks: ["a", "b"], newLinks: [], isDirty: false, saveSuccess: true });
  });
});

describe("buildAndValidate", () => {
  const types = ["film-cameras", "lenses"];

  it("builds the record, listing new links after the existing ones", () => {
    const state = apply(
      { type: "ADD_NEW_LINK" },
      { type: "UPDATE_NEW_LINK", index: 0, field: "id", value: "b" },
      { type: "UPDATE_NEW_LINK", index: 0, field: "url", value: "https://x" },
      { type: "UPDATE_NEW_LINK", index: 0, field: "title", value: "B" },
      { type: "SET_NEW_LINK_THUMBNAIL", index: 0, blob: new Blob(), preview: "" },
    );
    const result = buildAndValidate(state, types, new Set(["a"]));
    expect(result).toEqual({
      product: { model: "FE", productType: "film-cameras", aliases: [], relatedLinks: ["a", "b"], troubleshooting: [], body: "" },
    });
  });

  it("keeps the specs it doesn't edit", () => {
    const specs = { styles: ["slr"], film: ["35mm"], mounts: ["nikon-f"] };
    const state = productEditorReducer(createInitialState(), {
      type: "LOAD",
      product: {
        model: "FE", productType: "film-cameras", ...specs, aliases: [], relatedLinks: [], troubleshooting: [], body: "",
      },
    });
    expect(buildAndValidate(state, types, new Set())).toMatchObject({ product: specs });
  });

  it("refuses an unknown product type and a new link whose id is taken", () => {
    const state = apply(
      { type: "SET_FIELD", field: "productType", value: "spaceships" },
      { type: "ADD_NEW_LINK" },
      { type: "UPDATE_NEW_LINK", index: 0, field: "id", value: "a" },
    );
    const result = buildAndValidate(state, types, new Set(["a"]));
    expect("errors" in result && result.errors).toEqual(
      expect.arrayContaining(["Choose a product type", `New link 1: there's already a link called "a"`]),
    );
  });
});
