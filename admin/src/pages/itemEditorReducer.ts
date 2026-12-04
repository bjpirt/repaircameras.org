import type { ManufacturerPage } from "@shared/manufacturerPage";
import type { IaEntry } from "@shared/schemas/iaEntry";
import type { TakenSlugs } from "../content/takenSlugs";
import type { NewFileEntry } from "../services/github-content";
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

// A file being added to the page: one already on the Internet Archive, found
// from its link, or one shared elsewhere for the maintainer to upload
export interface NewFileFormState {
  source: "archive" | "shared";
  // For "archive": the pasted archive.org link and what looking it up found
  archiveInput: string;
  lookup: "idle" | "looking-up" | "found" | "failed";
  lookupError: string | null;
  found: IaEntry | null;
  // For "shared": where the contributor has shared the file
  sharedUrl: string;
  // The entry's id in site/_data/ia, suggested until the contributor edits it
  id: string;
  idEdited: boolean;
  title: string;
  description: string;
  thumbnailBlob: Blob | null;
  thumbnailPreview: string | null;
}

export type NewFileField = "archiveInput" | "sharedUrl" | "id" | "title" | "description";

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
  relatedLinks: string[];
  // Internet Archive files listed on the page
  relatedArchives: string[];
  otherFrontmatter: Record<string, unknown>;
  troubleshooting: TroubleshootingEntry[];
  newLinks: NewLinkFormState[];
  newFiles: NewFileFormState[];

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
  | { type: "ADD_RELATED_ARCHIVE"; fileId: string }
  | { type: "REMOVE_RELATED_ARCHIVE"; fileId: string }
  | { type: "ADD_RELATED_LINK"; linkId: string }
  | { type: "REMOVE_RELATED_LINK"; linkId: string }
  | { type: "ADD_TROUBLESHOOTING" }
  | { type: "REMOVE_TROUBLESHOOTING"; index: number }
  | { type: "UPDATE_TROUBLESHOOTING"; index: number; field: keyof TroubleshootingEntry; value: string }
  | { type: "ADD_NEW_LINK" }
  | { type: "REMOVE_NEW_LINK"; index: number }
  | { type: "UPDATE_NEW_LINK"; index: number; field: "id" | "title" | "url" | "description"; value: string }
  | { type: "SET_NEW_LINK_THUMBNAIL"; index: number; blob: Blob; preview: string }
  | { type: "ADD_NEW_FILE"; source: NewFileFormState["source"] }
  | { type: "REMOVE_NEW_FILE"; index: number }
  | { type: "UPDATE_NEW_FILE"; index: number; field: NewFileField; value: string }
  | { type: "SET_NEW_FILE_THUMBNAIL"; index: number; blob: Blob; preview: string }
  | { type: "LOOKUP_START"; index: number }
  | { type: "LOOKUP_FOUND"; index: number; entry: IaEntry; suggestedId: string }
  | { type: "LOOKUP_FAILED"; index: number; error: string }
  // The looked-up file is already on the site, so list it instead
  | { type: "USE_EXISTING_FILE"; index: number; fileId: string }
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
    relatedLinks: [],
    relatedArchives: [],
    otherFrontmatter: {},
    troubleshooting: [],
    newLinks: [],
    newFiles: [],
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

const withoutIndex = <T,>(list: T[], index: number) => list.filter((_, i) => i !== index);

const updateAt = <T,>(list: T[], index: number, update: (entry: T) => T) =>
  list.map((entry, i) => (i === index ? update(entry) : entry));

const emptyNewFile = (source: NewFileFormState["source"]): NewFileFormState => ({
  source,
  archiveInput: "",
  lookup: "idle",
  lookupError: null,
  found: null,
  sharedUrl: "",
  id: "",
  idEdited: false,
  title: "",
  description: "",
  thumbnailBlob: null,
  thumbnailPreview: null,
});

function updateNewFile(file: NewFileFormState, field: NewFileField, value: string): NewFileFormState {
  switch (field) {
    case "id":
      return { ...file, id: value, idEdited: true };
    case "title":
      // A shared file's id comes from its title; an archived one's from its identifier
      return {
        ...file,
        title: value,
        ...(file.source === "shared" && !file.idEdited ? { id: slugify(value) } : {}),
      };
    case "archiveInput":
      // A different link needs looking up again
      return { ...file, archiveInput: value, lookup: "idle", lookupError: null, found: null };
    default:
      return { ...file, [field]: value };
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

    case "ADD_RELATED_ARCHIVE":
      if (state.relatedArchives.includes(action.fileId)) return state;
      return edited(state, { relatedArchives: [...state.relatedArchives, action.fileId] });

    case "REMOVE_RELATED_ARCHIVE":
      return edited(state, { relatedArchives: without(state.relatedArchives, action.fileId) });

    case "ADD_NEW_FILE":
      return edited(state, { newFiles: [...state.newFiles, emptyNewFile(action.source)] });

    case "REMOVE_NEW_FILE":
      return edited(state, { newFiles: withoutIndex(state.newFiles, action.index) });

    case "UPDATE_NEW_FILE":
      return edited(state, {
        newFiles: updateAt(state.newFiles, action.index, (file) => updateNewFile(file, action.field, action.value)),
      });

    case "SET_NEW_FILE_THUMBNAIL":
      return edited(state, {
        newFiles: updateAt(state.newFiles, action.index, (file) => ({
          ...file,
          thumbnailBlob: action.blob,
          thumbnailPreview: action.preview,
        })),
      });

    case "LOOKUP_START":
      return {
        ...state,
        newFiles: updateAt(state.newFiles, action.index, (file) => ({ ...file, lookup: "looking-up", lookupError: null })),
      };

    case "LOOKUP_FOUND":
      return edited(state, {
        newFiles: updateAt(state.newFiles, action.index, (file) => ({
          ...file,
          lookup: "found",
          found: action.entry,
          title: action.entry.title,
          description: action.entry.description ?? "",
          id: file.idEdited ? file.id : action.suggestedId,
        })),
      });

    case "LOOKUP_FAILED":
      return {
        ...state,
        newFiles: updateAt(state.newFiles, action.index, (file) => ({
          ...file,
          lookup: "failed",
          lookupError: action.error,
          found: null,
        })),
      };

    case "USE_EXISTING_FILE":
      return edited(state, {
        newFiles: withoutIndex(state.newFiles, action.index),
        relatedArchives: state.relatedArchives.includes(action.fileId)
          ? state.relatedArchives
          : [...state.relatedArchives, action.fileId],
      });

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

    case "SET_LOADING":
      return { ...state, loading: action.loading };

    case "SAVE_START":
      return { ...state, saving: true, error: null, validationErrors: [] };

    case "SAVE_SUCCESS":
      return {
        ...state,
        // New links and files are now part of the page, so later saves keep them
        relatedLinks: action.saved.relatedLinks,
        relatedArchives: action.saved.relatedArchives,
        newLinks: [],
        newFiles: [],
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
  // File entries to create, listed on the page
  newFiles: NewFileEntry[];
  // For the reviewer: shared files to upload, carried in the commit message
  notes: string[];
}

function newLinkErrors(links: NewLinkFormState[]): string[] {
  return links.flatMap((link, i) => [
    ...(link.id ? [] : [`New link ${i + 1}: ID is required`]),
    ...(link.url ? [] : [`New link ${i + 1}: URL is required`]),
    ...(link.title ? [] : [`New link ${i + 1}: Title is required`]),
    ...(link.thumbnailBlob ? [] : [`New link ${i + 1}: Thumbnail is required`]),
  ]);
}

// File ids follow archive.org identifiers, which can include dots and underscores
const FILE_ID = /^[a-z0-9][a-z0-9._-]*$/;

const isWebAddress = (value: string) => {
  try {
    return ["http:", "https:"].includes(new URL(value).protocol);
  } catch {
    return false;
  }
};

function newFileErrors(files: NewFileFormState[], taken: TakenSlugs): string[] {
  const ids = files.map((file) => file.id);

  return files.flatMap((file, i) => {
    const label = `New file ${i + 1}`;
    const errors: string[] = [];

    if (file.source === "archive" && file.lookup !== "found") {
      errors.push(`${label}: look up its Internet Archive link first`);
    }
    if (file.source === "shared" && !isWebAddress(file.sharedUrl.trim())) {
      errors.push(`${label}: the shared link must be a full web address`);
    }
    if (!file.title.trim()) errors.push(`${label}: title is required`);

    if (!FILE_ID.test(file.id)) {
      errors.push(`${label}: id must be lowercase letters, numbers, dots, hyphens or underscores`);
    } else if (taken.files.has(file.id)) {
      errors.push(`${label}: there's already a file called "${file.id}"; attach it from the list instead`);
    } else if (ids.indexOf(file.id) !== i) {
      errors.push(`${label}: another new file is also called "${file.id}"`);
    }
    return errors;
  });
}

// A shared file's entry is complete apart from where it lives on the
// Internet Archive, which the maintainer fills in after uploading it
function newFileEntry(file: NewFileFormState): NewFileEntry {
  const title = file.title.trim();
  const description = file.description.trim() || undefined;
  const entry =
    file.source === "archive" && file.found
      ? { ...file.found, title, description }
      : { identifier: "", file: "", title, description };
  return { id: file.id, entry, thumbnail: file.thumbnailBlob };
}

const uploadNote = (file: NewFileFormState) =>
  `Upload "${file.title.trim()}" from ${file.sharedUrl.trim()} to the Internet Archive, ` +
  `then fill in "identifier" and "file" in site/_data/ia/${file.id}.json.`;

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

const withNew = (existing: string[], added: string[]) => [
  ...existing,
  ...added.filter((id) => id && !existing.includes(id)),
];

export function buildAndValidate(
  state: ItemEditorState,
  taken: TakenSlugs,
): ValidItem | { errors: string[] } {
  const result = ItemPageSchema.safeParse({
    manufacturer: state.manufacturer,
    model: state.model,
    body: state.body,
    aliases: state.aliases,
    relatedLinks: withNew(state.relatedLinks, state.newLinks.map((link) => link.id)),
    relatedArchives: withNew(state.relatedArchives, state.newFiles.map((file) => file.id)),
    troubleshooting: state.troubleshooting,
    otherFrontmatter: state.otherFrontmatter,
  });

  const errors = [
    ...locationErrors(state, taken),
    ...newFileErrors(state.newFiles, taken),
    ...newLinkErrors(state.newLinks),
    ...(result.success ? [] : result.error.issues.map((issue) => issue.message)),
  ];
  if (errors.length > 0 || !result.success) return { errors };

  return {
    page: result.data,
    newFiles: state.newFiles.map(newFileEntry),
    notes: state.newFiles.filter((file) => file.source === "shared").map(uploadNote),
    ...(state.isNewManufacturer
      ? { newManufacturer: { name: state.manufacturer.trim(), body: "", otherFrontmatter: {} } }
      : {}),
  };
}
