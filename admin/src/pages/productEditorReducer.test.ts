import { describe, it, expect } from "vitest";
import type { ProductFile } from "@shared/recordFiles";
import { testIndex } from "../test-utils";
import {
  buildAndValidate,
  createInitialState,
  productEditorReducer,
  removedSpecs,
  type ProductEditorAction,
} from "./productEditorReducer";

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

  it("keeps the specs as they were when nothing changes", () => {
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

describe("specs", () => {
  const types = ["film-cameras", "lenses", "camera-accessories"];
  const vocabularies = testIndex().specs;
  const product = (fields: Partial<ProductFile>): ProductFile => ({
    model: "X", productType: "lenses", aliases: [], relatedLinks: [], troubleshooting: [], body: "", ...fields,
  });
  const load = (fields: Partial<ProductFile>, ...actions: ProductEditorAction[]) =>
    [{ type: "LOAD", product: product(fields) } as ProductEditorAction, ...actions].reduce(
      productEditorReducer,
      createInitialState(),
    );
  const type = (field: "productType" | "focalLength" | "longestFocalLength" | "maxAperture", value: string) =>
    ({ type: "SET_FIELD", field, value }) as const;
  const build = (state: ReturnType<typeof load>) => buildAndValidate(state, types, new Set(), vocabularies);

  it("adds and removes styles, film and mounts, leaving out an empty list", () => {
    const state = load(
      { productType: "film-cameras", styles: ["slr"] },
      { type: "REMOVE_SPEC", field: "styles", slug: "slr" },
      { type: "ADD_SPEC", field: "film", slug: "120" },
      { type: "ADD_SPEC", field: "film", slug: "120" },
      { type: "ADD_SPEC", field: "mounts", slug: "nikon-f" },
    );
    expect(state.isDirty).toBe(true);
    expect(build(state)).toEqual({
      product: product({ productType: "film-cameras", film: ["120"], mounts: ["nikon-f"] }),
    });
  });

  it("shows one focal length for a prime and two for a zoom, and saves both the same", () => {
    const prime = { focalLength: { min: 50, max: 50 }, maxAperture: 1.4 };
    const zoom = { focalLength: { min: 70, max: 210 }, maxAperture: 4 };
    expect(load(prime)).toMatchObject({ focalLength: "50", longestFocalLength: "", maxAperture: "1.4" });
    expect(load(zoom)).toMatchObject({ focalLength: "70", longestFocalLength: "210" });
    expect(build(load(prime))).toEqual({ product: product(prime) });
    expect(build(load(zoom))).toEqual({ product: product(zoom) });
  });

  it("refuses a focal length or aperture that makes no sense", () => {
    expect(build(load({}, type("focalLength", "50mm"), type("maxAperture", "0")))).toEqual({
      errors: [
        "Focal length must be a number above 0, such as 50",
        "Maximum aperture must be a number above 0, such as 2.8",
      ],
    });
    expect(build(load({}, type("longestFocalLength", "210")))).toEqual({
      errors: ["Enter the zoom's shortest focal length too"],
    });
    expect(build(load({}, type("focalLength", "210"), type("longestFocalLength", "70")))).toEqual({
      errors: ["The longest focal length can't be below the shortest"],
    });
  });

  it("keeps the notes on blank specs until they're filled in or the type changes", () => {
    const specsChecked = { mounts: "none: fixed lens", film: "unsure: no box" };
    const camera = { productType: "film-cameras", specsChecked };
    expect(build(load(camera))).toEqual({ product: product(camera) });

    const filled = load(camera, { type: "ADD_SPEC", field: "film", slug: "120" });
    expect(build(filled)).toEqual({
      product: product({ productType: "film-cameras", film: ["120"], specsChecked: { mounts: "none: fixed lens" } }),
    });

    const retyped = load(camera, type("productType", "lenses"));
    expect(build(retyped)).toEqual({ product: product({}) });
    expect(build(productEditorReducer(retyped, type("productType", "film-cameras")))).toEqual({ product: product(camera) });

    // Once saved as another type they're gone for good
    const saved = productEditorReducer(retyped, { type: "SAVE_SUCCESS", saved: product({}) });
    expect(build(productEditorReducer(saved, type("productType", "film-cameras")))).toEqual({
      product: product({ productType: "film-cameras" }),
    });
  });

  it("leaves out what a new type can't have, but only once it's saved", () => {
    const lens = { styles: ["zoom"], mounts: ["nikon-f"], focalLength: { min: 70, max: 210 }, maxAperture: 4 };
    const state = load(lens, type("productType", "camera-accessories"));
    expect(removedSpecs(state, vocabularies)).toEqual(["Zoom", "Nikon F", "focal length", "maximum aperture"]);
    const saved = product({ productType: "camera-accessories" });
    expect(build(state)).toEqual({ product: saved });

    const back = productEditorReducer(state, type("productType", "lenses"));
    expect(removedSpecs(back, vocabularies)).toEqual([]);
    expect(build(back)).toEqual({ product: product(lens) });

    const after = productEditorReducer(state, { type: "SAVE_SUCCESS", saved });
    expect(after).toMatchObject({ styles: [], mounts: [], focalLength: "", longestFocalLength: "", maxAperture: "" });
  });
});
