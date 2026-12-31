import {
  fitListSpecs,
  isLens,
  specChoices,
  type ListSpec,
  type SpecChoice,
  type SpecVocabularies,
} from "@shared/productSpecs";
import type { SpecsChecked } from "@shared/schemas/records";
import type { LensField, ProductEditorState } from "../pages/productEditorReducer";
import ResourcePicker from "./ResourcePicker";
import "./ProductSpecsEditor.css";

interface Props {
  product: Pick<ProductEditorState, "productType" | ListSpec | LensField>;
  // Missing until the content index has loaded
  vocabularies: SpecVocabularies | undefined;
  // What saving will take off, as the product's type can't have it
  removed: string[];
  // Why specs that have been looked up are blank
  notes?: SpecsChecked;
  onAdd: (field: ListSpec, slug: string) => void;
  onRemove: (field: ListSpec, slug: string) => void;
  onType: (field: LensField, value: string) => void;
}

const LENS_FIELDS: { field: LensField; label: string; placeholder: string }[] = [
  { field: "focalLength", label: "Focal length (mm)", placeholder: "e.g. 50" },
  { field: "longestFocalLength", label: "Longest focal length (mm), zooms only", placeholder: "e.g. 210" },
  { field: "maxAperture", label: "Maximum aperture (f-number)", placeholder: "e.g. 2.8" },
];

const NOTE_LABELS: Record<keyof SpecsChecked, string> = {
  styles: "Style",
  film: "Film",
  mounts: "Lens mount",
  focalLength: "Focal length",
  maxAperture: "Maximum aperture",
};
const NOTE_FIELDS = Object.keys(NOTE_LABELS) as (keyof SpecsChecked)[];

// The choices for a type, and any the product has that the content index
// doesn't know yet, so they can still be seen and removed
const withUnknown = (choices: SpecChoice[], chosen: string[]): SpecChoice[] => [
  ...choices,
  ...chosen.filter((slug) => !choices.some((c) => c.slug === slug)).map((slug) => ({ slug, label: slug })),
];

// What a product is beyond its type: its styles, film and lens mounts, and a
// lens's focal length and aperture. Only shows what its type can have
export default function ProductSpecsEditor({ product, vocabularies, removed, notes = {}, onAdd, onRemove, onType }: Props) {
  const { productType } = product;
  if (!vocabularies) return null;

  const chosen = fitListSpecs(productType, product, vocabularies).specs;
  const choices = specChoices(productType, vocabularies);
  const styles = withUnknown(choices.styles, chosen.styles);
  const film = withUnknown(choices.film, chosen.film);
  const mounts = withUnknown(choices.mounts, chosen.mounts);
  const lens = isLens(productType);
  if (!lens && removed.length === 0 && styles.length + film.length + mounts.length === 0) return null;

  const checkboxes = (field: ListSpec, legend: string, options: SpecChoice[]) =>
    options.length > 0 && (
      <fieldset className="spec-choices">
        <legend>{legend}</legend>
        {options.map(({ slug, label }) => (
          <label key={slug}>
            <input
              type="checkbox"
              checked={chosen[field].includes(slug)}
              onChange={(e) => (e.target.checked ? onAdd : onRemove)(field, slug)}
            />
            {label}
          </label>
        ))}
      </fieldset>
    );

  return (
    <section className="editor-section">
      <h3>Specifications</h3>
      <p className="field-hint-neutral">Used to group and filter products. Leave out anything you aren't sure of.</p>
      {removed.length > 0 && (
        <p className="field-hint" role="status">
          Saving will remove what this product type doesn't have: {removed.join(", ")}.
        </p>
      )}
      {NOTE_FIELDS.filter((field) => notes[field] && product[field].length === 0).map((field) => (
        <p key={field} className="field-hint-neutral">
          {NOTE_LABELS[field]} is blank after checking ({notes[field]})
        </p>
      ))}
      {checkboxes("styles", "Style", styles)}
      {checkboxes("film", "Film", film)}
      {mounts.length > 0 && (
        <>
          <h4>Lens mount</h4>
          <ResourcePicker
            resources={mounts.map(({ slug, label, note }) => ({ id: slug, title: label, note }))}
            selectedIds={chosen.mounts}
            placeholder="Search lens mounts..."
            onAdd={(slug) => onAdd("mounts", slug)}
            onRemove={(slug) => onRemove("mounts", slug)}
          />
        </>
      )}
      {lens && (
        <div className="field-row spec-lens">
          {LENS_FIELDS.map(({ field, label, placeholder }) => (
            <div key={field} className="field-group">
              <label>
                {label}
                <input
                  type="text"
                  inputMode="decimal"
                  placeholder={placeholder}
                  value={product[field]}
                  onChange={(e) => onType(field, e.target.value)}
                />
              </label>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
