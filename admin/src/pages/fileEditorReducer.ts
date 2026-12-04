import { IaEntrySchema, isPendingUpload, type IaEntry } from "@shared/schemas/iaEntry";
import type { ItemRef } from "../services/github-content";

// State for editing an Internet Archive file entry and which pages list it

export type FileField = "identifier" | "file" | "title" | "description" | "publication" | "date" | "issue";

export interface FileEditorState {
  id: string;
  fields: Record<FileField, string>;
  size: number | undefined;
  thumbnailBlob: Blob | null;
  thumbnailPreview: string | null;
  // Pages to add the file to, and to take it off, when saved
  attach: ItemRef[];
  detach: ItemRef[];
  lookup: "idle" | "looking-up" | "failed";
  lookupError: string | null;

  loading: boolean;
  saving: boolean;
  isDirty: boolean;
  error: string | null;
  validationErrors: string[];
  saveSuccess: boolean;
}

export type FileEditorAction =
  | { type: "LOAD_ENTRY"; entry: IaEntry }
  | { type: "SET_FIELD"; field: FileField; value: string }
  | { type: "SET_THUMBNAIL"; blob: Blob; preview: string }
  | { type: "ATTACH"; item: ItemRef }
  | { type: "DETACH"; item: ItemRef }
  | { type: "LOOKUP_START" }
  // Where the file lives on the Internet Archive, filled in after uploading
  | { type: "LOOKUP_FOUND"; entry: IaEntry }
  | { type: "LOOKUP_FAILED"; error: string }
  | { type: "SAVE_START" }
  | { type: "SAVE_SUCCESS" }
  | { type: "SET_ERROR"; error: string }
  | { type: "SET_VALIDATION_ERRORS"; errors: string[] }
  | { type: "CLEAR_SAVE_SUCCESS" };

const NO_FIELDS: Record<FileField, string> = {
  identifier: "",
  file: "",
  title: "",
  description: "",
  publication: "",
  date: "",
  issue: "",
};

export function createInitialState(id: string): FileEditorState {
  return {
    id,
    fields: NO_FIELDS,
    size: undefined,
    thumbnailBlob: null,
    thumbnailPreview: null,
    attach: [],
    detach: [],
    lookup: "idle",
    lookupError: null,
    loading: true,
    saving: false,
    isDirty: false,
    error: null,
    validationErrors: [],
    saveSuccess: false,
  };
}

export const itemKey = ({ section, manufacturerSlug, slug }: ItemRef) => `${section}/${manufacturerSlug}/${slug}`;

const sameItem = (a: ItemRef) => (b: ItemRef) => itemKey(a) === itemKey(b);

const edited = (state: FileEditorState, changes: Partial<FileEditorState>): FileEditorState => ({
  ...state,
  ...changes,
  isDirty: true,
  saveSuccess: false,
});

export function fileEditorReducer(state: FileEditorState, action: FileEditorAction): FileEditorState {
  switch (action.type) {
    case "LOAD_ENTRY": {
      const { entry } = action;
      return {
        ...state,
        fields: {
          identifier: entry.identifier,
          file: entry.file,
          title: entry.title,
          description: entry.description ?? "",
          publication: entry.publication ?? "",
          date: entry.date ?? "",
          issue: entry.issue ?? "",
        },
        size: entry.size,
        loading: false,
        isDirty: false,
      };
    }

    case "SET_FIELD":
      return edited(state, { fields: { ...state.fields, [action.field]: action.value } });

    case "SET_THUMBNAIL":
      return edited(state, { thumbnailBlob: action.blob, thumbnailPreview: action.preview });

    // Undoing a pending change cancels it rather than queueing the opposite
    case "ATTACH":
      return state.detach.some(sameItem(action.item))
        ? edited(state, { detach: state.detach.filter((i) => !sameItem(action.item)(i)) })
        : edited(state, { attach: [...state.attach.filter((i) => !sameItem(action.item)(i)), action.item] });

    case "DETACH":
      return state.attach.some(sameItem(action.item))
        ? edited(state, { attach: state.attach.filter((i) => !sameItem(action.item)(i)) })
        : edited(state, { detach: [...state.detach.filter((i) => !sameItem(action.item)(i)), action.item] });

    case "LOOKUP_START":
      return { ...state, lookup: "looking-up", lookupError: null };

    case "LOOKUP_FOUND":
      return edited(state, {
        lookup: "idle",
        fields: { ...state.fields, identifier: action.entry.identifier, file: action.entry.file },
        size: action.entry.size,
      });

    case "LOOKUP_FAILED":
      return { ...state, lookup: "failed", lookupError: action.error };

    case "SAVE_START":
      return { ...state, saving: true, error: null, validationErrors: [] };

    case "SAVE_SUCCESS":
      return { ...state, saving: false, isDirty: false, saveSuccess: true, attach: [], detach: [], thumbnailBlob: null };

    case "SET_ERROR":
      return { ...state, error: action.error, loading: false, saving: false };

    case "SET_VALIDATION_ERRORS":
      return { ...state, validationErrors: action.errors, saving: false };

    case "CLEAR_SAVE_SUCCESS":
      return { ...state, saveSuccess: false };
  }
}

// The pages listing the file once pending changes are saved
export function pagesListingFile(current: ItemRef[], state: FileEditorState): ItemRef[] {
  const kept = current.filter((item) => !state.detach.some(sameItem(item)));
  return [...kept, ...state.attach.filter((item) => !kept.some(sameItem(item)))];
}

const optional = (value: string) => value.trim() || undefined;

export function buildAndValidate(state: FileEditorState): { entry: IaEntry } | { errors: string[] } {
  const { fields } = state;
  const result = IaEntrySchema.safeParse({
    identifier: fields.identifier.trim(),
    file: fields.file.trim(),
    title: fields.title.trim(),
    description: optional(fields.description),
    size: state.size,
    publication: optional(fields.publication),
    date: optional(fields.date),
    issue: optional(fields.issue),
  });

  if (!result.success) return { errors: result.error.issues.map((issue) => issue.message) };
  return { entry: result.data };
}

export const isWaitingForUpload = (state: FileEditorState) => isPendingUpload(state.fields);
