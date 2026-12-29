import { ProductRecordSchema } from "@shared/schemas/records";
import type { ProductFile } from "@shared/recordFiles";
import { pickSpecs } from "@shared/productSpecs";
import type { ProductSpecs, TroubleshootingEntry } from "@shared/schemas/records";

// State for editing a product's record (data/products/{make}/{model}.md).
// Products are created by the importer with the first document about them;
// the id, and so the page's URL, is fixed. Which documents a product lists is
// each document's Products, set in the library app.

export interface NewLinkFormState {
  id: string;
  title: string;
  url: string;
  description: string;
  thumbnailBlob: Blob | null;
  thumbnailPreview: string | null;
}

export interface ProductEditorState {
  model: string;
  productType: string;
  aliases: string[];
  relatedLinks: string[];
  troubleshooting: TroubleshootingEntry[];
  body: string;
  // Not edited here yet, but kept when the record is saved
  specs: ProductSpecs;
  newLinks: NewLinkFormState[];

  loading: boolean;
  saving: boolean;
  isDirty: boolean;
  error: string | null;
  validationErrors: string[];
  saveSuccess: boolean;
}

export type ProductEditorAction =
  | { type: "LOAD"; product: ProductFile }
  | { type: "SET_FIELD"; field: "model" | "productType" | "body"; value: string }
  | { type: "ADD_ALIAS"; alias: string }
  | { type: "REMOVE_ALIAS"; alias: string }
  | { type: "ADD_RELATED_LINK"; linkId: string }
  | { type: "REMOVE_RELATED_LINK"; linkId: string }
  | { type: "ADD_TROUBLESHOOTING" }
  | { type: "REMOVE_TROUBLESHOOTING"; index: number }
  | { type: "UPDATE_TROUBLESHOOTING"; index: number; field: keyof TroubleshootingEntry; value: string }
  | { type: "ADD_NEW_LINK" }
  | { type: "REMOVE_NEW_LINK"; index: number }
  | { type: "UPDATE_NEW_LINK"; index: number; field: "id" | "title" | "url" | "description"; value: string }
  | { type: "SET_NEW_LINK_THUMBNAIL"; index: number; blob: Blob; preview: string }
  | { type: "SAVE_START" }
  // Carries the record as saved, which lists any links created in this save
  | { type: "SAVE_SUCCESS"; saved: ProductFile }
  | { type: "SET_ERROR"; error: string | null }
  | { type: "SET_VALIDATION_ERRORS"; errors: string[] }
  | { type: "CLEAR_SAVE_SUCCESS" };

export const createInitialState = (): ProductEditorState => ({
  model: "",
  productType: "",
  aliases: [],
  relatedLinks: [],
  troubleshooting: [],
  body: "",
  specs: {},
  newLinks: [],
  loading: true,
  saving: false,
  isDirty: false,
  error: null,
  validationErrors: [],
  saveSuccess: false,
});

const edited = (state: ProductEditorState, changes: Partial<ProductEditorState>): ProductEditorState => ({
  ...state,
  ...changes,
  isDirty: true,
  saveSuccess: false,
});

const without = <T,>(list: T[], value: T) => list.filter((entry) => entry !== value);
const withoutIndex = <T,>(list: T[], index: number) => list.filter((_, i) => i !== index);
const updateAt = <T,>(list: T[], index: number, update: (entry: T) => T) =>
  list.map((entry, i) => (i === index ? update(entry) : entry));

export function productEditorReducer(state: ProductEditorState, action: ProductEditorAction): ProductEditorState {
  switch (action.type) {
    case "LOAD": {
      const { product } = action;
      return {
        ...state,
        model: product.model,
        productType: product.productType,
        aliases: product.aliases,
        relatedLinks: product.relatedLinks,
        troubleshooting: product.troubleshooting,
        body: product.body,
        specs: pickSpecs(product),
        loading: false,
        isDirty: false,
      };
    }
    case "SET_FIELD":
      return edited(state, { [action.field]: action.value });
    case "ADD_ALIAS": {
      const alias = action.alias.trim();
      if (!alias || state.aliases.includes(alias)) return state;
      return edited(state, { aliases: [...state.aliases, alias] });
    }
    case "REMOVE_ALIAS":
      return edited(state, { aliases: without(state.aliases, action.alias) });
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
      return edited(state, { troubleshooting: withoutIndex(state.troubleshooting, action.index) });
    case "UPDATE_TROUBLESHOOTING":
      return edited(state, {
        troubleshooting: updateAt(state.troubleshooting, action.index, (entry) => ({
          ...entry,
          [action.field]: action.value,
        })),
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
      return edited(state, { newLinks: withoutIndex(state.newLinks, action.index) });
    }
    case "UPDATE_NEW_LINK":
      return edited(state, {
        newLinks: updateAt(state.newLinks, action.index, (link) => ({ ...link, [action.field]: action.value })),
      });
    case "SET_NEW_LINK_THUMBNAIL":
      return edited(state, {
        newLinks: updateAt(state.newLinks, action.index, (link) => ({
          ...link,
          thumbnailBlob: action.blob,
          thumbnailPreview: action.preview,
        })),
      });
    case "SAVE_START":
      return { ...state, saving: true, error: null, validationErrors: [] };
    case "SAVE_SUCCESS":
      return {
        ...state,
        // New links are now part of the record, so later saves keep them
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

function newLinkErrors(links: NewLinkFormState[], takenLinks: Set<string>): string[] {
  const ids = links.map((link) => link.id);
  return links.flatMap((link, i) => {
    const label = `New link ${i + 1}`;
    return [
      ...(link.id ? [] : [`${label}: ID is required`]),
      ...(link.id && takenLinks.has(link.id) ? [`${label}: there's already a link called "${link.id}"`] : []),
      ...(link.id && ids.indexOf(link.id) !== i ? [`${label}: another new link is also called "${link.id}"`] : []),
      ...(link.url ? [] : [`${label}: URL is required`]),
      ...(link.title ? [] : [`${label}: Title is required`]),
      ...(link.thumbnailBlob ? [] : [`${label}: Thumbnail is required`]),
    ];
  });
}

export function buildAndValidate(
  state: ProductEditorState,
  productTypes: string[],
  takenLinks: Set<string>,
): { product: ProductFile } | { errors: string[] } {
  const relatedLinks = [
    ...state.relatedLinks,
    ...state.newLinks.map((link) => link.id).filter((id) => id && !state.relatedLinks.includes(id)),
  ];
  const result = ProductRecordSchema.safeParse({
    model: state.model.trim(),
    productType: state.productType,
    ...state.specs,
    aliases: state.aliases,
    relatedLinks,
    troubleshooting: state.troubleshooting,
  });
  const errors = [
    ...(result.success ? [] : result.error.issues.map((issue) => issue.message)),
    ...(productTypes.length > 0 && !productTypes.includes(state.productType)
      ? [`Choose a product type`]
      : []),
    ...newLinkErrors(state.newLinks, takenLinks),
  ];
  if (errors.length > 0 || !result.success) return { errors };
  return { product: { ...result.data, body: state.body } };
}
