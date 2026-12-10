import { MakeRecordSchema } from "@shared/schemas/records";
import type { MakeFile } from "@shared/recordFiles";

// State for editing a make's record (data/makes/{make}.md). Makes are created
// by the importer with the first document about them; the id is fixed.

export interface MakeEditorState {
  name: string;
  // The name when loaded, for the save message
  savedName: string | null;
  aliases: string[];
  body: string;

  loading: boolean;
  saving: boolean;
  isDirty: boolean;
  error: string | null;
  validationErrors: string[];
  saveSuccess: boolean;
}

export type MakeEditorAction =
  | { type: "LOAD"; make: MakeFile }
  | { type: "SET_NAME"; name: string }
  | { type: "SET_BODY"; body: string }
  | { type: "ADD_ALIAS"; alias: string }
  | { type: "REMOVE_ALIAS"; alias: string }
  | { type: "SAVE_START" }
  | { type: "SAVE_SUCCESS"; saved: MakeFile }
  | { type: "SET_ERROR"; error: string | null }
  | { type: "SET_VALIDATION_ERRORS"; errors: string[] }
  | { type: "CLEAR_SAVE_SUCCESS" };

export const createInitialState = (): MakeEditorState => ({
  name: "",
  savedName: null,
  aliases: [],
  body: "",
  loading: true,
  saving: false,
  isDirty: false,
  error: null,
  validationErrors: [],
  saveSuccess: false,
});

const edited = (state: MakeEditorState, changes: Partial<MakeEditorState>): MakeEditorState => ({
  ...state,
  ...changes,
  isDirty: true,
  saveSuccess: false,
});

export function makeEditorReducer(state: MakeEditorState, action: MakeEditorAction): MakeEditorState {
  switch (action.type) {
    case "LOAD":
      return {
        ...state,
        name: action.make.name,
        savedName: action.make.name,
        aliases: action.make.aliases,
        body: action.make.body,
        loading: false,
        isDirty: false,
      };
    case "SET_NAME":
      return edited(state, { name: action.name });
    case "SET_BODY":
      return edited(state, { body: action.body });
    case "ADD_ALIAS": {
      const alias = action.alias.trim();
      if (!alias || state.aliases.includes(alias)) return state;
      return edited(state, { aliases: [...state.aliases, alias] });
    }
    case "REMOVE_ALIAS":
      return edited(state, { aliases: state.aliases.filter((a) => a !== action.alias) });
    case "SAVE_START":
      return { ...state, saving: true, error: null, validationErrors: [] };
    case "SAVE_SUCCESS":
      return { ...state, savedName: action.saved.name, saving: false, isDirty: false, saveSuccess: true };
    case "SET_ERROR":
      return { ...state, error: action.error, loading: false, saving: false };
    case "SET_VALIDATION_ERRORS":
      return { ...state, validationErrors: action.errors, saving: false };
    case "CLEAR_SAVE_SUCCESS":
      return { ...state, saveSuccess: false };
  }
}

export function buildAndValidate(state: MakeEditorState): { make: MakeFile } | { errors: string[] } {
  const result = MakeRecordSchema.safeParse({ name: state.name.trim(), aliases: state.aliases });
  if (!result.success) return { errors: result.error.issues.map((issue) => issue.message) };
  return { make: { ...result.data, body: state.body } };
}

// "Rename make: Asahi to Pentax", or "Update make: Pentax"
export const makeSaveMessage = (name: string, savedName: string | null): string =>
  savedName !== null && savedName !== name ? `Rename make: ${savedName} to ${name}` : `Update make: ${name}`;
