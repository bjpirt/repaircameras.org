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
      const taken = { items: new Set(["canon/ef-50mm-f1-8"]), manufacturers: new Set(["canon"]), files: new Set<string>() };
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
      const taken = { items: new Set<string>(), manufacturers: new Set(["canon"]), files: new Set<string>() };
      expect(errorsOf({ ...ready, isNewManufacturer: true }, taken)).toContain(
        'There\'s already a manufacturer at "canon"; choose it from the list',
      );
    });
  });
});

describe("files on the page", () => {
  const archived = { identifier: "repaircameras-nikon-fe-manual", file: "nikon-fe-manual.pdf", title: "Nikon FE Manual", size: 99 };

  it("attaches and detaches existing files", () => {
    let state = apply(existingPage(), { type: "ADD_RELATED_ARCHIVE", fileId: "a" }, { type: "ADD_RELATED_ARCHIVE", fileId: "a" });
    expect(state.relatedArchives).toEqual(["a"]);
    state = apply(state, { type: "REMOVE_RELATED_ARCHIVE", fileId: "a" });
    expect(state.relatedArchives).toEqual([]);
  });

  it("fills in a new file from its Internet Archive lookup", () => {
    const state = apply(
      existingPage(),
      { type: "ADD_NEW_FILE", source: "archive" },
      { type: "UPDATE_NEW_FILE", index: 0, field: "archiveInput", value: "https://archive.org/details/x" },
      { type: "LOOKUP_START", index: 0 },
      { type: "LOOKUP_FOUND", index: 0, entry: { ...archived, description: "Full manual" }, suggestedId: "nikon-fe-manual" },
    );
    expect(state.newFiles[0]).toMatchObject({
      lookup: "found",
      id: "nikon-fe-manual",
      title: "Nikon FE Manual",
      description: "Full manual",
    });
  });

  it("needs looking up again when the link changes", () => {
    const state = apply(
      existingPage(),
      { type: "ADD_NEW_FILE", source: "archive" },
      { type: "LOOKUP_FOUND", index: 0, entry: archived, suggestedId: "nikon-fe-manual" },
      { type: "UPDATE_NEW_FILE", index: 0, field: "archiveInput", value: "https://archive.org/details/other" },
    );
    expect(state.newFiles[0]).toMatchObject({ lookup: "idle", found: null });
  });

  it("keeps an id the contributor typed when the lookup finishes", () => {
    const state = apply(
      existingPage(),
      { type: "ADD_NEW_FILE", source: "archive" },
      { type: "UPDATE_NEW_FILE", index: 0, field: "id", value: "my-id" },
      { type: "LOOKUP_FOUND", index: 0, entry: archived, suggestedId: "nikon-fe-manual" },
    );
    expect(state.newFiles[0].id).toBe("my-id");
  });

  it("suggests a shared file's id from its title", () => {
    const state = apply(
      existingPage(),
      { type: "ADD_NEW_FILE", source: "shared" },
      { type: "UPDATE_NEW_FILE", index: 0, field: "title", value: "Nikon FE Repair Guide" },
    );
    expect(state.newFiles[0].id).toBe("nikon-fe-repair-guide");
  });

  it("records a failed lookup", () => {
    const state = apply(
      existingPage(),
      { type: "ADD_NEW_FILE", source: "archive" },
      { type: "LOOKUP_FAILED", index: 0, error: "No such item" },
    );
    expect(state.newFiles[0]).toMatchObject({ lookup: "failed", lookupError: "No such item" });
  });

  it("lists a file the site already has instead of adding it again", () => {
    const state = apply(existingPage(), { type: "ADD_NEW_FILE", source: "archive" }, { type: "USE_EXISTING_FILE", index: 0, fileId: "known" });
    expect(state.newFiles).toEqual([]);
    expect(state.relatedArchives).toEqual(["known"]);
  });

  describe("validation", () => {
    const withFiles = (...actions: ItemEditorAction[]) => apply(existingPage(), ...actions);

    it("creates an archived file's entry and lists it on the page", () => {
      const result = validOrThrow(
        withFiles(
          { type: "ADD_NEW_FILE", source: "archive" },
          { type: "LOOKUP_FOUND", index: 0, entry: archived, suggestedId: "nikon-fe-manual" },
          { type: "SET_NEW_FILE_THUMBNAIL", index: 0, blob: thumbnail, preview: "blob:x" },
        ),
      );
      expect(result.page.relatedArchives).toEqual(["nikon-fe-manual"]);
      expect(result.newFiles).toEqual([{ id: "nikon-fe-manual", entry: archived, thumbnail }]);
      expect(result.notes).toEqual([]);
    });

    it("creates a shared file's entry waiting for upload, with a note for the reviewer", () => {
      const result = validOrThrow(
        withFiles(
          { type: "ADD_NEW_FILE", source: "shared" },
          { type: "UPDATE_NEW_FILE", index: 0, field: "sharedUrl", value: "https://drive.example.com/fe.pdf" },
          { type: "UPDATE_NEW_FILE", index: 0, field: "title", value: "Nikon FE Repair Guide" },
        ),
      );
      expect(result.newFiles).toEqual([
        {
          id: "nikon-fe-repair-guide",
          entry: { identifier: "", file: "", title: "Nikon FE Repair Guide", description: undefined },
          thumbnail: null,
        },
      ]);
      expect(result.notes).toEqual([
        'Upload "Nikon FE Repair Guide" from https://drive.example.com/fe.pdf to the Internet Archive, ' +
          'then fill in "identifier" and "file" in site/_data/ia/nikon-fe-repair-guide.json.',
      ]);
    });

    it("explains what a new file is missing", () => {
      expect(
        errorsOf(withFiles({ type: "ADD_NEW_FILE", source: "archive" }, { type: "ADD_NEW_FILE", source: "shared" })),
      ).toEqual([
        "New file 1: look up its Internet Archive link first",
        "New file 1: title is required",
        "New file 1: id must be lowercase letters, numbers, dots, hyphens or underscores",
        "New file 2: the shared link must be a full web address",
        "New file 2: title is required",
        "New file 2: id must be lowercase letters, numbers, dots, hyphens or underscores",
      ]);
    });

    it("won't reuse the id of an existing or another new file", () => {
      const state = withFiles(
        { type: "ADD_NEW_FILE", source: "shared" },
        { type: "UPDATE_NEW_FILE", index: 0, field: "title", value: "Known File" },
        { type: "UPDATE_NEW_FILE", index: 0, field: "sharedUrl", value: "https://x.com/a" },
        { type: "ADD_NEW_FILE", source: "shared" },
        { type: "UPDATE_NEW_FILE", index: 1, field: "title", value: "Twin" },
        { type: "UPDATE_NEW_FILE", index: 1, field: "sharedUrl", value: "https://x.com/b" },
        { type: "ADD_NEW_FILE", source: "shared" },
        { type: "UPDATE_NEW_FILE", index: 2, field: "title", value: "Twin" },
        { type: "UPDATE_NEW_FILE", index: 2, field: "sharedUrl", value: "https://x.com/c" },
      );
      const taken = { ...NOTHING_TAKEN, files: new Set(["known-file"]) };
      expect(errorsOf(state, taken)).toEqual([
        'New file 1: there\'s already a file called "known-file"; attach it from the list instead',
        'New file 3: another new file is also called "twin"',
      ]);
    });
  });

  it("SAVE_SUCCESS keeps new files listed and clears the forms", () => {
    const state = apply(existingPage(), { type: "ADD_NEW_FILE", source: "shared" });
    const saved = { ...validOrThrow(existingPage()).page, relatedArchives: ["new-file"] };
    expect(itemEditorReducer(state, { type: "SAVE_SUCCESS", saved })).toMatchObject({
      relatedArchives: ["new-file"],
      newFiles: [],
    });
  });
});
