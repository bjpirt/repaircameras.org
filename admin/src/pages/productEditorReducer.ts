import { ProductRecordSchema } from "@shared/schemas/records";
import type { ProductFile } from "@shared/recordFiles";
import { fitListSpecs, isLens, pickChecked, type ListSpec, type SpecVocabularies } from "@shared/productSpecs";
import type { ProductSpecs, SpecsChecked, TroubleshootingEntry } from "@shared/schemas/records";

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
  // What it is beyond its type. Those another type has stay here while the type
  // is being changed, and are left out when it's saved
  styles: string[];
  film: string[];
  mounts: string[];
  // As typed. A prime has only the first focal length
  focalLength: string;
  longestFocalLength: string;
  maxAperture: string;
  // Why each blank spec is blank, for the type the product was saved as
  checked: { productType: string; notes: SpecsChecked | undefined };
  newLinks: NewLinkFormState[];

  loading: boolean;
  saving: boolean;
  isDirty: boolean;
  error: string | null;
  validationErrors: string[];
  saveSuccess: boolean;
}

export type LensField = "focalLength" | "longestFocalLength" | "maxAperture";
type TextField = "model" | "productType" | "body" | LensField;

export type ProductEditorAction =
  | { type: "LOAD"; product: ProductFile }
  | { type: "SET_FIELD"; field: TextField; value: string }
  | { type: "ADD_SPEC"; field: ListSpec; slug: string }
  | { type: "REMOVE_SPEC"; field: ListSpec; slug: string }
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
  styles: [],
  film: [],
  mounts: [],
  focalLength: "",
  longestFocalLength: "",
  maxAperture: "",
  checked: { productType: "", notes: undefined },
  newLinks: [],
  loading: true,
  saving: false,
  isDirty: false,
  error: null,
  validationErrors: [],
  saveSuccess: false,
});

const specFields = ({ productType, specsChecked, styles, film, mounts, focalLength, maxAperture }: ProductFile) => ({
  styles: styles ?? [],
  film: film ?? [],
  mounts: mounts ?? [],
  focalLength: focalLength ? String(focalLength.min) : "",
  longestFocalLength: focalLength && focalLength.max !== focalLength.min ? String(focalLength.max) : "",
  maxAperture: maxAperture === undefined ? "" : String(maxAperture),
  checked: { productType, notes: specsChecked },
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
        ...specFields(product),
        loading: false,
        isDirty: false,
      };
    }
    case "SET_FIELD":
      return edited(state, { [action.field]: action.value });
    case "ADD_SPEC":
      if (state[action.field].includes(action.slug)) return state;
      return edited(state, { [action.field]: [...state[action.field], action.slug] });
    case "REMOVE_SPEC":
      return edited(state, { [action.field]: without(state[action.field], action.slug) });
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
        // Without any the saved type can't have
        ...specFields(action.saved),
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

type LensSpec = "focalLength" | "maxAperture";

// A lens's focal length and aperture as typed, and what's wrong with them
function readLensFields(state: ProductEditorState): Pick<ProductSpecs, LensSpec> & { errors: string[] } {
  const errors: string[] = [];
  const read = (typed: string, what: string, example: string) => {
    const text = typed.trim();
    if (!text) return undefined;
    const value = /^\d*\.?\d+$/.test(text) ? Number(text) : 0;
    if (value > 0) return value;
    errors.push(`${what} must be a number above 0, such as ${example}`);
    return undefined;
  };
  const min = read(state.focalLength, "Focal length", "50");
  const max = read(state.longestFocalLength, "Longest focal length", "210");
  const maxAperture = read(state.maxAperture, "Maximum aperture", "2.8");
  if (state.longestFocalLength.trim() && !state.focalLength.trim()) {
    errors.push("Enter the zoom's shortest focal length too");
  }
  const backwards = min !== undefined && max !== undefined && min > max;
  if (backwards) {
    errors.push("The longest focal length can't be below the shortest");
  }
  return {
    ...(min === undefined || backwards ? {} : { focalLength: { min, max: max ?? min } }),
    ...(maxAperture === undefined ? {} : { maxAperture }),
    errors,
  };
}

// The notes saving will keep: those for specs still blank, unless the type changes
function keptNotes(state: ProductEditorState, specs: ProductSpecs): SpecsChecked | undefined {
  const { productType, notes } = state.checked;
  return productType === state.productType ? pickChecked(notes, specs) : undefined;
}

// What saving will take off the product because its type can't have it
export function removedSpecs(state: ProductEditorState, vocabularies: SpecVocabularies | undefined): string[] {
  const lists = vocabularies ? fitListSpecs(state.productType, state, vocabularies).removed : [];
  if (isLens(state.productType)) return lists;
  return [
    ...lists,
    ...(state.focalLength || state.longestFocalLength ? ["focal length"] : []),
    ...(state.maxAperture ? ["maximum aperture"] : []),
  ];
}

export function buildAndValidate(
  state: ProductEditorState,
  productTypes: string[],
  takenLinks: Set<string>,
  // Without them (the content index didn't load) every style, film and mount is kept
  vocabularies?: SpecVocabularies,
): { product: ProductFile } | { errors: string[] } {
  const relatedLinks = [
    ...state.relatedLinks,
    ...state.newLinks.map((link) => link.id).filter((id) => id && !state.relatedLinks.includes(id)),
  ];
  const { styles, film, mounts } = vocabularies
    ? fitListSpecs(state.productType, state, vocabularies).specs
    : state;
  const { errors: lensErrors, ...lensSpecs } = isLens(state.productType) ? readLensFields(state) : { errors: [] };
  const specs: ProductSpecs = {
    ...(styles.length > 0 ? { styles } : {}),
    ...(film.length > 0 ? { film } : {}),
    ...(mounts.length > 0 ? { mounts } : {}),
    ...lensSpecs,
  };
  const specsChecked = keptNotes(state, specs);
  const result = ProductRecordSchema.safeParse({
    model: state.model.trim(),
    productType: state.productType,
    ...specs,
    ...(specsChecked ? { specsChecked } : {}),
    aliases: state.aliases,
    relatedLinks,
    troubleshooting: state.troubleshooting,
  });
  const errors = [
    ...(result.success ? [] : result.error.issues.map((issue) => issue.message)),
    ...(productTypes.length > 0 && !productTypes.includes(state.productType)
      ? [`Choose a product type`]
      : []),
    ...lensErrors,
    ...newLinkErrors(state.newLinks, takenLinks),
  ];
  if (errors.length > 0 || !result.success) return { errors };
  return { product: { ...result.data, body: state.body } };
}
