import type { ManufacturerPage } from "@shared/manufacturerPage";
import type { TakenSlugs } from "../content/takenSlugs";
import type { Section } from "@shared/sections";
import { slugify } from "@shared/slug";
import { slugErrors } from "../content/slugErrors";
import { ItemPageSchema, type ItemPage, type TroubleshootingEntry } from "@shared/types/itemPage";

// State for editing one camera or lens page

export interface NewLinkFormState {
  id: string;
  title: string;
  url: string;
  description: string;
  thumbnailBlob: Blob | null;
  thumbnailPreview: string | null;
}

export interface ItemEditorState {
  section: Section;
  isNew: boolean;

  // Where the page lives. Fixed once it exists; a new page suggests them from
  // the names until the contributor types their own.
  manufacturerSlug: string;
  slug: string;
  slugEdited: boolean;
  // A new page can be for a manufacturer that doesn't exist yet
  isNewManufacturer: boolean;
  manufacturerSlugEdited: boolean;

  manufacturer: string;
  model: string;
  body: string;
  aliases: string[];
  relatedFiles: string[];
  relatedLinks: string[];
  // Preserved from the loaded page; not editable in the UI yet
  relatedArchives: string[];
  otherFrontmatter: Record<string, unknown>;
  troubleshooting: TroubleshootingEntry[];
  newLinks: NewLinkFormState[];

  availablePdfs: string[];

  loading: boolean;
  saving: boolean;
  isDirty: boolean;
  error: string | null;
  validationErrors: string[];
  saveSuccess: boolean;
}

type TextField = "model" | "body" | "slug" | "manufacturerSlug";

export type ItemEditorAction =
  | { type: "LOAD_PAGE"; page: ItemPage }
  | { type: "SET_FIELD"; field: TextField; value: string }
  | { type: "CHOOSE_MANUFACTURER"; slug: string; name: string }
  | { type: "START_NEW_MANUFACTURER" }
  | { type: "SET_NEW_MANUFACTURER_NAME"; name: string }
  | { type: "ADD_ALIAS"; alias: string }
  | { type: "REMOVE_ALIAS"; alias: string }
  | { type: "ADD_RELATED_FILE"; fileId: string }
  | { type: "REMOVE_RELATED_FILE"; fileId: string }
  | { type: "ADD_RELATED_LINK"; linkId: string }
  | { type: "REMOVE_RELATED_LINK"; linkId: string }
  | { type: "ADD_TROUBLESHOOTING" }
  | { type: "REMOVE_TROUBLESHOOTING"; index: number }
  | { type: "UPDATE_TROUBLESHOOTING"; index: number; field: keyof TroubleshootingEntry; value: string }
  | { type: "ADD_NEW_LINK" }
  | { type: "REMOVE_NEW_LINK"; index: number }
  | { type: "UPDATE_NEW_LINK"; index: number; field: "id" | "title" | "url" | "description"; value: string }
  | { type: "SET_NEW_LINK_THUMBNAIL"; index: number; blob: Blob; preview: string }
  | { type: "SET_AVAILABLE_PDFS"; pdfs: string[] }
  | { type: "SET_LOADING"; loading: boolean }
  | { type: "SAVE_START" }
  // Carries the page as saved, which includes any links created in this save
  | { type: "SAVE_SUCCESS"; saved: ItemPage }
  | { type: "SET_ERROR"; error: string | null }
  | { type: "SET_VALIDATION_ERRORS"; errors: string[] }
  | { type: "CLEAR_SAVE_SUCCESS" };

export interface NewItemOptions {
  // Pre-selected when adding a model from a manufacturer's page
  manufacturerSlug?: string;
  manufacturerName?: string;
}

export function createInitialState(
  section: Section,
  existing: { manufacturerSlug: string; slug: string } | null,
  options: NewItemOptions = {},
): ItemEditorState {
  return {
    section,
    isNew: existing === null,
    manufacturerSlug: existing?.manufacturerSlug ?? options.manufacturerSlug ?? "",
    slug: existing?.slug ?? "",
    slugEdited: false,
    isNewManufacturer: false,
    manufacturerSlugEdited: false,
    manufacturer: options.manufacturerName ?? "",
    model: "",
    body: "",
    aliases: [],
    relatedFiles: [],
    relatedLinks: [],
    relatedArchives: [],
    otherFrontmatter: {},
    troubleshooting: [],
    newLinks: [],
    availablePdfs: [],
    loading: existing !== null,
    saving: false,
    isDirty: false,
    error: null,
    validationErrors: [],
    saveSuccess: false,
  };
}

// Every edit marks the page as changed since the last save
const edited = (state: ItemEditorState, changes: Partial<ItemEditorState>): ItemEditorState => ({
  ...state,
  ...changes,
  isDirty: true,
  saveSuccess: false,
});

const without = <T,>(list: T[], value: T) => list.filter((entry) => entry !== value);

function setField(state: ItemEditorState, field: TextField, value: string): ItemEditorState {
  switch (field) {
    case "model":
      return edited(state, {
        model: value,
        ...(state.isNew && !state.slugEdited ? { slug: slugify(value) } : {}),
      });
    case "slug":
      return edited(state, { slug: value, slugEdited: true });
    case "manufacturerSlug":
      return edited(state, { manufacturerSlug: value, manufacturerSlugEdited: true });
    case "body":
      return edited(state, { body: value });
  }
}

export function itemEditorReducer(state: ItemEditorState, action: ItemEditorAction): ItemEditorState {
  switch (action.type) {
    case "LOAD_PAGE": {
      const { page } = action;
      return {
        ...state,
        manufacturer: page.manufacturer,
        model: page.model,
        body: page.body,
        aliases: page.aliases,
        relatedFiles: page.relatedFiles,
        relatedLinks: page.relatedLinks,
        relatedArchives: page.relatedArchives,
        otherFrontmatter: page.otherFrontmatter,
        troubleshooting: page.troubleshooting,
        loading: false,
        isDirty: false,
      };
    }

    case "SET_FIELD":
      return setField(state, action.field, action.value);

    case "CHOOSE_MANUFACTURER":
      return edited(state, {
        isNewManufacturer: false,
        manufacturerSlug: action.slug,
        manufacturer: action.name,
      });

    case "START_NEW_MANUFACTURER":
      return edited(state, {
        isNewManufacturer: true,
        manufacturerSlug: "",
        manufacturer: "",
        manufacturerSlugEdited: false,
      });

    case "SET_NEW_MANUFACTURER_NAME":
      return edited(state, {
        manufacturer: action.name,
        ...(!state.manufacturerSlugEdited ? { manufacturerSlug: slugify(action.name) } : {}),
      });

    case "ADD_ALIAS": {
      const alias = action.alias.trim();
      if (!alias || state.aliases.includes(alias)) return state;
      return edited(state, { aliases: [...state.aliases, alias] });
    }

    case "REMOVE_ALIAS":
      return edited(state, { aliases: without(state.aliases, action.alias) });

    case "ADD_RELATED_FILE":
      if (state.relatedFiles.includes(action.fileId)) return state;
      return edited(state, { relatedFiles: [...state.relatedFiles, action.fileId] });

    case "REMOVE_RELATED_FILE":
      return edited(state, { relatedFiles: without(state.relatedFiles, action.fileId) });

    case "ADD_RELATED_LINK":
      if (state.relatedLinks.includes(action.linkId)) return state;
      return edited(state, { relatedLinks: [...state.relatedLinks, action.linkId] });

    case "REMOVE_RELATED_LINK":
      return edited(state, { relatedLinks: without(state.relatedLinks, action.linkId) });

    case "ADD_TROUBLESHOOTING":
      return edited(state, {
        troubleshooting: [...state.troubleshooting, { symptom: "", cause: "", solution: "" }],
      });

    case "REMOVE_TROUBLESHOOTING":
      return edited(state, {
        troubleshooting: state.troubleshooting.filter((_, i) => i !== action.index),
      });

    case "UPDATE_TROUBLESHOOTING":
      return edited(state, {
        troubleshooting: state.troubleshooting.map((entry, i) =>
          i === action.index ? { ...entry, [action.field]: action.value } : entry,
        ),
      });

    case "ADD_NEW_LINK":
      return edited(state, {
        newLinks: [
          ...state.newLinks,
          { id: "", title: "", url: "", description: "", thumbnailBlob: null, thumbnailPreview: null },
        ],
      });

    case "REMOVE_NEW_LINK": {
      const link = state.newLinks[action.index];
      if (link?.thumbnailPreview) URL.revokeObjectURL(link.thumbnailPreview);
      return edited(state, { newLinks: state.newLinks.filter((_, i) => i !== action.index) });
    }

    case "UPDATE_NEW_LINK":
      return edited(state, {
        newLinks: state.newLinks.map((link, i) =>
          i === action.index ? { ...link, [action.field]: action.value } : link,
        ),
      });

    case "SET_NEW_LINK_THUMBNAIL":
      return edited(state, {
        newLinks: state.newLinks.map((link, i) =>
          i === action.index ? { ...link, thumbnailBlob: action.blob, thumbnailPreview: action.preview } : link,
        ),
      });

    case "SET_AVAILABLE_PDFS":
      return { ...state, availablePdfs: action.pdfs };

    case "SET_LOADING":
      return { ...state, loading: action.loading };

    case "SAVE_START":
      return { ...state, saving: true, error: null, validationErrors: [] };

    case "SAVE_SUCCESS":
      return {
        ...state,
        // New links are now part of the page, so later saves keep them
        relatedLinks: action.saved.relatedLinks,
        newLinks: [],
        saving: false,
        isDirty: false,
        saveSuccess: true,
      };

    case "SET_ERROR":
      return { ...state, error: action.error, loading: false, saving: false };

    case "SET_VALIDATION_ERRORS":
      return { ...state, validationErrors: action.errors, saving: false };

    case "CLEAR_SAVE_SUCCESS":
      return { ...state, saveSuccess: false };
  }
}

export interface ValidItem {
  page: ItemPage;
  // Set when the save also creates the manufacturer
  newManufacturer?: ManufacturerPage;
}


function newLinkErrors(links: NewLinkFormState[]): string[] {
  return links.flatMap((link, i) => [
    ...(link.id ? [] : [`New link ${i + 1}: ID is required`]),
    ...(link.url ? [] : [`New link ${i + 1}: URL is required`]),
    ...(link.title ? [] : [`New link ${i + 1}: Title is required`]),
    ...(link.thumbnailBlob ? [] : [`New link ${i + 1}: Thumbnail is required`]),
  ]);
}

function locationErrors(state: ItemEditorState, taken: TakenSlugs): string[] {
  if (!state.isNew) return [];

  const errors = [...slugErrors("Page address", state.slug)];

  if (state.isNewManufacturer) {
    errors.push(...slugErrors("Manufacturer address", state.manufacturerSlug));
    if (taken.manufacturers.has(state.manufacturerSlug)) {
      errors.push(`There's already a manufacturer at "${state.manufacturerSlug}"; choose it from the list`);
    }
  } else if (!state.manufacturerSlug) {
    errors.push("Choose a manufacturer");
  }

  if (taken.items.has(`${state.manufacturerSlug}/${state.slug}`)) {
    errors.push(`There's already a page at "${state.manufacturerSlug}/${state.slug}"`);
  }
  return errors;
}

export function buildAndValidate(
  state: ItemEditorState,
  taken: TakenSlugs,
): ValidItem | { errors: string[] } {
  const newLinkIds = state.newLinks.map((link) => link.id).filter(Boolean);
  const result = ItemPageSchema.safeParse({
    manufacturer: state.manufacturer,
    model: state.model,
    body: state.body,
    aliases: state.aliases,
    relatedFiles: state.relatedFiles,
    relatedLinks: [...state.relatedLinks, ...newLinkIds.filter((id) => !state.relatedLinks.includes(id))],
    relatedArchives: state.relatedArchives,
    troubleshooting: state.troubleshooting,
    otherFrontmatter: state.otherFrontmatter,
  });

  const errors = [
    ...locationErrors(state, taken),
    ...newLinkErrors(state.newLinks),
    ...(result.success ? [] : result.error.issues.map((issue) => issue.message)),
  ];
  if (errors.length > 0 || !result.success) return { errors };

  return {
    page: result.data,
    ...(state.isNewManufacturer
      ? { newManufacturer: { name: state.manufacturer.trim(), body: "", otherFrontmatter: {} } }
      : {}),
  };
}
