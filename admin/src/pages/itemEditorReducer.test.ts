import { describe, it, expect } from "vitest";
import {
  buildAndValidate,
  createInitialState,
  itemEditorReducer,
  type ItemEditorAction,
  type ItemEditorState,
} from "./itemEditorReducer";
import { NOTHING_TAKEN, type TakenSlugs } from "../content/takenSlugs";

const existingPage = (overrides: Partial<ItemEditorState> = {}): ItemEditorState => ({
  ...createInitialState("cameras", { manufacturerSlug: "nikon", slug: "fe" }),
  manufacturer: "Nikon",
  model: "FE",
  body: "A classic SLR.",
  loading: false,
  ...overrides,
});

const newPage = (overrides: Partial<ItemEditorState> = {}): ItemEditorState => ({
  ...createInitialState("lenses", null),
  ...overrides,
});

const apply = (state: ItemEditorState, ...actions: ItemEditorAction[]) =>
  actions.reduce(itemEditorReducer, state);

const validOrThrow = (state: ItemEditorState, taken: TakenSlugs = NOTHING_TAKEN) => {
  const result = buildAndValidate(state, taken);
  if ("errors" in result) throw new Error(result.errors.join(", "));
  return result;
};

const errorsOf = (state: ItemEditorState, taken: TakenSlugs = NOTHING_TAKEN) => {
  const result = buildAndValidate(state, taken);
  return "errors" in result ? result.errors : [];
};

const thumbnail = new Blob(["jpg"]);

describe("createInitialState", () => {
  it("starts loading an existing page at its address", () => {
    const state = createInitialState("cameras", { manufacturerSlug: "nikon", slug: "fe" });
    expect(state).toMatchObject({ isNew: false, loading: true, manufacturerSlug: "nikon", slug: "fe" });
  });

  it("starts a new page empty and ready", () => {
    expect(createInitialState("lenses", null)).toMatchObject({ isNew: true, loading: false, section: "lenses" });
  });
});

describe("itemEditorReducer", () => {
  it("LOAD_PAGE fills in the page and clears loading", () => {
    const state = apply(createInitialState("cameras", { manufacturerSlug: "nikon", slug: "f55" }), {
      type: "LOAD_PAGE",
      page: {
        manufacturer: "Nikon",
        model: "F55",
        body: "An SLR.",
        aliases: ["N55"],
        relatedFiles: [],
        relatedLinks: ["video"],
        relatedArchives: ["manual"],
        troubleshooting: [],
        otherFrontmatter: { tags: ["cameras"] },
      },
    });

    expect(state).toMatchObject({
      model: "F55",
      aliases: ["N55"],
      relatedLinks: ["video"],
      relatedArchives: ["manual"],
      otherFrontmatter: { tags: ["cameras"] },
      loading: false,
      isDirty: false,
    });
  });

  it("marks the page changed on any edit", () => {
    const state = apply(existingPage({ saveSuccess: true }), { type: "SET_FIELD", field: "body", value: "New" });
    expect(state).toMatchObject({ body: "New", isDirty: true, saveSuccess: false });
  });

  describe("slugs for a new page", () => {
    it("suggests the page address from the model", () => {
      const state = apply(newPage(), { type: "SET_FIELD", field: "model", value: "EF 24mm f/2.8" });
      expect(state.slug).toBe("ef-24mm-f2-8");
    });

    it("stops suggesting once the contributor types their own", () => {
      const state = apply(
        newPage(),
        { type: "SET_FIELD", field: "slug", value: "ef-24" },
        { type: "SET_FIELD", field: "model", value: "EF 24mm f/2.8" },
      );
      expect(state.slug).toBe("ef-24");
    });

    it("never changes an existing page's address", () => {
      const state = apply(existingPage(), { type: "SET_FIELD", field: "model", value: "FE2" });
      expect(state.slug).toBe("fe");
    });

    it("suggests a new manufacturer's address from its name", () => {
      const state = apply(
        newPage(),
        { type: "START_NEW_MANUFACTURER" },
        { type: "SET_NEW_MANUFACTURER_NAME", name: "Voigtländer" },
      );
      expect(state).toMatchObject({ isNewManufacturer: true, manufacturer: "Voigtländer", manufacturerSlug: "voigtlander" });
    });
  });

  it("CHOOSE_MANUFACTURER picks an existing manufacturer", () => {
    const state = apply(
      newPage(),
      { type: "START_NEW_MANUFACTURER" },
      { type: "CHOOSE_MANUFACTURER", slug: "canon", name: "Canon" },
    );
    expect(state).toMatchObject({ isNewManufacturer: false, manufacturerSlug: "canon", manufacturer: "Canon" });
  });

  it("adds trimmed aliases once and removes them", () => {
    let state = apply(existingPage(), { type: "ADD_ALIAS", alias: " N55 " }, { type: "ADD_ALIAS", alias: "N55" });
    expect(state.aliases).toEqual(["N55"]);
    state = apply(state, { type: "REMOVE_ALIAS", alias: "N55" });
    expect(state.aliases).toEqual([]);
  });

  it("ignores blank aliases", () => {
    expect(apply(existingPage(), { type: "ADD_ALIAS", alias: "  " }).isDirty).toBe(false);
  });

  it("adds and removes related links without duplicates", () => {
    let state = apply(
      existingPage(),
      { type: "ADD_RELATED_LINK", linkId: "video" },
      { type: "ADD_RELATED_LINK", linkId: "video" },
    );
    expect(state.relatedLinks).toEqual(["video"]);
    state = apply(state, { type: "REMOVE_RELATED_LINK", linkId: "video" });
    expect(state.relatedLinks).toEqual([]);
  });

  it("edits troubleshooting entries", () => {
    const state = apply(
      existingPage(),
      { type: "ADD_TROUBLESHOOTING" },
      { type: "ADD_TROUBLESHOOTING" },
      { type: "UPDATE_TROUBLESHOOTING", index: 1, field: "symptom", value: "Stuck shutter" },
      { type: "REMOVE_TROUBLESHOOTING", index: 0 },
    );
    expect(state.troubleshooting).toEqual([{ symptom: "Stuck shutter", cause: "", solution: "" }]);
  });

  it("edits new links", () => {
    const state = apply(
      existingPage(),
      { type: "ADD_NEW_LINK" },
      { type: "UPDATE_NEW_LINK", index: 0, field: "title", value: "Teardown" },
      { type: "SET_NEW_LINK_THUMBNAIL", index: 0, blob: thumbnail, preview: "blob:x" },
    );
    expect(state.newLinks[0]).toMatchObject({ title: "Teardown", thumbnailBlob: thumbnail });
  });

  it("SAVE_SUCCESS keeps links created in the save, so the next save doesn't drop them", () => {
    const state = apply(
      existingPage({ relatedLinks: ["old"], isDirty: true, saving: true }),
      { type: "ADD_NEW_LINK" },
    );
    const saved = { ...validOrThrow(existingPage()).page, relatedLinks: ["old", "new"] };

    const next = itemEditorReducer(state, { type: "SAVE_SUCCESS", saved });

    expect(next).toMatchObject({ relatedLinks: ["old", "new"], newLinks: [], isDirty: false, saving: false, saveSuccess: true });
    expect(validOrThrow(next).page.relatedLinks).toEqual(["old", "new"]);
  });

  it("SET_ERROR stops loading and saving", () => {
    expect(apply(existingPage({ saving: true }), { type: "SET_ERROR", error: "Boom" })).toMatchObject({
      error: "Boom",
      saving: false,
      loading: false,
    });
  });
});

describe("buildAndValidate", () => {
  it("returns the page for a valid edit, keeping fields the UI doesn't show", () => {
    const { page, newManufacturer } = validOrThrow(
      existingPage({ aliases: ["FE Black"], relatedArchives: ["manual"], otherFrontmatter: { tags: ["cameras"] } }),
    );
    expect(page).toMatchObject({
      manufacturer: "Nikon",
      model: "FE",
      aliases: ["FE Black"],
      relatedArchives: ["manual"],
      otherFrontmatter: { tags: ["cameras"] },
    });
    expect(newManufacturer).toBeUndefined();
  });

  it("requires a model", () => {
    expect(errorsOf(existingPage({ model: "" }))).toContain("Model is required");
  });

  it("adds new link ids to the page's links", () => {
    const { page } = validOrThrow(
      existingPage({
        relatedLinks: ["old"],
        newLinks: [{ id: "new", title: "T", url: "https://x", description: "", thumbnailBlob: thumbnail, thumbnailPreview: null }],
      }),
    );
    expect(page.relatedLinks).toEqual(["old", "new"]);
  });

  it("requires every field of a new link", () => {
    expect(
      errorsOf(existingPage({ newLinks: [{ id: "", title: "", url: "", description: "", thumbnailBlob: null, thumbnailPreview: null }] })),
    ).toEqual([
      "New link 1: ID is required",
      "New link 1: URL is required",
      "New link 1: Title is required",
      "New link 1: Thumbnail is required",
    ]);
  });

  describe("a new page", () => {
    const ready = newPage({ manufacturerSlug: "canon", manufacturer: "Canon", model: "EF 50mm f/1.8", slug: "ef-50mm-f1-8" });

    it("is valid with a manufacturer, model and address", () => {
      expect(validOrThrow(ready).page.model).toBe("EF 50mm f/1.8");
    });

    it("needs a manufacturer chosen", () => {
      expect(errorsOf({ ...ready, manufacturerSlug: "", manufacturer: "" })).toContain("Choose a manufacturer");
    });

    it("needs a well-formed address that isn't reserved", () => {
      expect(errorsOf({ ...ready, slug: "" })).toContain("Page address is required");
      expect(errorsOf({ ...ready, slug: "EF 50" })).toContain(
        "Page address must be lowercase letters and numbers separated by hyphens",
      );
      expect(errorsOf({ ...ready, slug: "new" })).toContain('Page address can\'t be "new"');
    });

    it("can't take the address of an existing page", () => {
      const taken = { items: new Set(["canon/ef-50mm-f1-8"]), manufacturers: new Set(["canon"]) };
      expect(errorsOf(ready, taken)).toContain('There\'s already a page at "canon/ef-50mm-f1-8"');
    });

    it("creates the manufacturer too when it's new", () => {
      const { newManufacturer } = validOrThrow({
        ...ready,
        isNewManufacturer: true,
        manufacturer: " Tamron ",
        manufacturerSlug: "tamron",
      });
      expect(newManufacturer).toEqual({ name: "Tamron", body: "", otherFrontmatter: {} });
    });

    it("won't create a manufacturer that already exists", () => {
      const taken = { items: new Set<string>(), manufacturers: new Set(["canon"]) };
      expect(errorsOf({ ...ready, isNewManufacturer: true }, taken)).toContain(
        'There\'s already a manufacturer at "canon"; choose it from the list',
      );
    });
  });
});
