import { ManufacturerPageSchema, type ManufacturerPage } from "@shared/manufacturerPage";
import type { Section } from "@shared/sections";
import { slugify } from "@shared/slug";
import { slugErrors } from "../content/slugErrors";
import type { TakenSlugs } from "../content/takenSlugs";

// State for editing a manufacturer's index page, or creating one

export interface ManufacturerEditorState {
  section: Section;
  isNew: boolean;
  slug: string;
  slugEdited: boolean;
  name: string;
  // The name when loaded, so a rename can update the manufacturer's models
  savedName: string | null;
  body: string;
  otherFrontmatter: Record<string, unknown>;

  loading: boolean;
  saving: boolean;
  isDirty: boolean;
  error: string | null;
  validationErrors: string[];
  saveSuccess: boolean;
}

export type ManufacturerEditorAction =
  | { type: "LOAD_PAGE"; page: ManufacturerPage }
  | { type: "SET_SECTION"; section: Section }
  | { type: "SET_NAME"; name: string }
  | { type: "SET_SLUG"; slug: string }
  | { type: "SET_BODY"; body: string }
  | { type: "SAVE_START" }
  | { type: "SAVE_SUCCESS"; saved: ManufacturerPage }
  | { type: "SET_ERROR"; error: string | null }
  | { type: "SET_VALIDATION_ERRORS"; errors: string[] }
  | { type: "CLEAR_SAVE_SUCCESS" };

export function createInitialState(section: Section, existingSlug: string | null): ManufacturerEditorState {
  return {
    section,
    isNew: existingSlug === null,
    slug: existingSlug ?? "",
    slugEdited: false,
    name: "",
    savedName: null,
    body: "",
    otherFrontmatter: {},
    loading: existingSlug !== null,
    saving: false,
    isDirty: false,
    error: null,
    validationErrors: [],
    saveSuccess: false,
  };
}

const edited = (
  state: ManufacturerEditorState,
  changes: Partial<ManufacturerEditorState>,
): ManufacturerEditorState => ({ ...state, ...changes, isDirty: true, saveSuccess: false });

export function manufacturerEditorReducer(
  state: ManufacturerEditorState,
  action: ManufacturerEditorAction,
): ManufacturerEditorState {
  switch (action.type) {
    case "LOAD_PAGE":
      return {
        ...state,
        name: action.page.name,
        savedName: action.page.name,
        body: action.page.body,
        otherFrontmatter: action.page.otherFrontmatter,
        loading: false,
        isDirty: false,
      };
    case "SET_SECTION":
      return edited(state, { section: action.section });
    case "SET_NAME":
      return edited(state, {
        name: action.name,
        ...(state.isNew && !state.slugEdited ? { slug: slugify(action.name) } : {}),
      });
    case "SET_SLUG":
      return edited(state, { slug: action.slug, slugEdited: true });
    case "SET_BODY":
      return edited(state, { body: action.body });
    case "SAVE_START":
      return { ...state, saving: true, error: null, validationErrors: [] };
    case "SAVE_SUCCESS":
      return {
        ...state,
        savedName: action.saved.name,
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

export function buildAndValidate(
  state: ManufacturerEditorState,
  taken: TakenSlugs,
): { page: ManufacturerPage } | { errors: string[] } {
  const result = ManufacturerPageSchema.safeParse({
    name: state.name,
    body: state.body,
    otherFrontmatter: state.otherFrontmatter,
  });

  const errors = [
    ...(result.success ? [] : result.error.issues.map((issue) => issue.message)),
    ...(state.isNew ? slugErrors("Address", state.slug) : []),
    ...(state.isNew && taken.manufacturers.has(state.slug)
      ? [`There's already a manufacturer at "${state.slug}"`]
      : []),
  ];

  if (errors.length > 0 || !result.success) return { errors };
  return { page: result.data };
}
