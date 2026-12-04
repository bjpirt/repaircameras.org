import { useCallback, useEffect, useReducer, useRef, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router";
import { isSection, manufacturerPath, SECTION_LABELS, SECTIONS, type Section } from "@shared/sections";
import { useContentIndex } from "../content/ContentIndexContext";
import { takenSlugs } from "../content/takenSlugs";
import { useDraft } from "../drafts/DraftContext";
import { useUnsavedEdits } from "../hooks/useUnsavedEdits";
import { useSession } from "../session";
import { fetchManufacturerPage, manufacturerSaveChanges, pathExists } from "../services/github-content";
import EditorMessages from "../components/EditorMessages";
import LeaveConfirmation from "../components/LeaveConfirmation";
import { buildAndValidate, createInitialState, manufacturerEditorReducer } from "./manufacturerEditorReducer";

// The message for a manufacturer save, e.g. "Rename lens manufacturer: Asahi to Pentax"
export function manufacturerSaveMessage(
  section: Section,
  name: string,
  savedName: string | null,
): string {
  const what = `${SECTION_LABELS[section].singular} manufacturer`;
  if (savedName === null) return `Add ${what}: ${name}`;
  if (savedName !== name) return `Rename ${what}: ${savedName} to ${name}`;
  return `Update ${what}: ${name}`;
}

// Edits a manufacturer's name and description, or creates a manufacturer.
// /{section}/{slug} edits; /manufacturers/new?section=lenses creates.
export default function ManufacturerEditor({ section: routeSection }: { section?: Section }) {
  const { manufacturer: slugParam } = useParams();
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const { token } = useSession();
  const { source, saveChanges, progress } = useDraft();
  const contentIndex = useContentIndex();
  const index = contentIndex.status === "ready" ? contentIndex.index : null;

  const requestedSection = searchParams.get("section");
  const initialSection = routeSection ?? (isSection(requestedSection) ? requestedSection : "cameras");
  const [state, dispatch] = useReducer(manufacturerEditorReducer, null, () =>
    createInitialState(initialSection, slugParam ?? null),
  );
  const { section } = state;
  const labels = SECTION_LABELS[section];
  const blocker = useUnsavedEdits(state.isDirty);

  // Read from wherever the draft was when the editor opened
  const sourceRef = useRef(source);
  useEffect(() => {
    if (!slugParam) return;
    let cancelled = false;
    fetchManufacturerPage(token, sourceRef.current, section, slugParam)
      .then((page) => !cancelled && dispatch({ type: "LOAD_PAGE", page }))
      .catch(
        (err) =>
          !cancelled &&
          dispatch({ type: "SET_ERROR", error: err instanceof Error ? err.message : "Failed to load" }),
      );
    return () => {
      cancelled = true;
    };
  }, [token, slugParam, section]);

  const [createdPath, setCreatedPath] = useState<string | null>(null);
  useEffect(() => {
    if (createdPath && !state.isDirty) navigate(createdPath, { replace: true });
  }, [createdPath, state.isDirty, navigate]);

  const handleSave = useCallback(async () => {
    const result = buildAndValidate(state, takenSlugs(index, section));
    if ("errors" in result) {
      dispatch({ type: "SET_VALIDATION_ERRORS", errors: result.errors });
      return;
    }

    dispatch({ type: "SAVE_START" });
    try {
      if (state.isNew && (await pathExists(token, source, manufacturerPath(section, state.slug)))) {
        throw new Error(`There's already a manufacturer at "${state.slug}"`);
      }
      const changes = await manufacturerSaveChanges(token, source, section, state.slug, result.page, state.savedName);
      await saveChanges(changes, manufacturerSaveMessage(section, result.page.name, state.savedName));

      dispatch({ type: "SAVE_SUCCESS", saved: result.page });
      if (state.isNew) setCreatedPath(`/${section}/${state.slug}`);
    } catch (err) {
      dispatch({ type: "SET_ERROR", error: err instanceof Error ? err.message : "Failed to save" });
    }
  }, [state, index, section, token, source, saveChanges]);

  if (state.loading) return <div className="loading">Loading manufacturer...</div>;

  if (state.error && !state.isNew && state.savedName === null) {
    return (
      <div className="error-screen">
        <p>{state.error}</p>
        <Link to={`/${section}`}>Back to {labels.pluralTitle.toLowerCase()}</Link>
      </div>
    );
  }

  const models = index?.items.filter((i) => i.section === section && i.manufacturerSlug === state.slug) ?? [];
  const isRename = state.savedName !== null && state.name.trim() !== state.savedName;

  return (
    <div className="editor-page">
      <div className="editor-header">
        <Link to={`/${section}`} className="back-link">
          Back to {labels.pluralTitle.toLowerCase()}
        </Link>
        <h2>{state.isNew ? "New manufacturer" : `Edit ${labels.singular} manufacturer`}</h2>
        <div className="editor-header-actions">
          <button onClick={handleSave} disabled={state.saving} className="btn-primary">
            {state.saving ? "Saving..." : "Save to draft"}
          </button>
        </div>
      </div>

      <EditorMessages
        error={state.error}
        validationErrors={state.validationErrors}
        saveSuccess={state.saveSuccess}
        progress={progress}
        onClearSaveSuccess={() => dispatch({ type: "CLEAR_SAVE_SUCCESS" })}
      />

      <section className="editor-section">
        <h3>Details</h3>
        <div className="field-group">
          {state.isNew && (
            <label>
              Makes
              <select
                value={section}
                onChange={(e) => dispatch({ type: "SET_SECTION", section: e.target.value as Section })}
              >
                {SECTIONS.map((s) => (
                  <option key={s} value={s}>
                    {SECTION_LABELS[s].pluralTitle}
                  </option>
                ))}
              </select>
            </label>
          )}
          <label>
            Name
            <input
              type="text"
              value={state.name}
              onChange={(e) => dispatch({ type: "SET_NAME", name: e.target.value })}
            />
          </label>
          {isRename && models.length > 0 && (
            <p className="field-hint">
              Saving renames the manufacturer on its {models.length} {labels.singular} pages too.
            </p>
          )}
          {state.isNew && (
            <>
              <label>
                Address
                <input
                  type="text"
                  value={state.slug}
                  onChange={(e) => dispatch({ type: "SET_SLUG", slug: e.target.value })}
                  placeholder="e.g. tamron"
                />
              </label>
              <div className="slug-preview">/{section}/{state.slug || "…"}/ — this can't be changed later</div>
            </>
          )}
        </div>
      </section>

      <section className="editor-section">
        <h3>Description</h3>
        <textarea
          className="editor-textarea"
          aria-label="Description"
          value={state.body}
          onChange={(e) => dispatch({ type: "SET_BODY", body: e.target.value })}
          rows={5}
          placeholder="Shown above the list of models (markdown, optional)"
        />
      </section>

      {!state.isNew && (
        <section className="editor-section">
          <h3>{labels.pluralTitle}</h3>
          <ul className="manufacturer-models">
            {models.map((item) => (
              <li key={item.slug}>
                <Link to={`/${section}/${state.slug}/${item.slug}`}>{item.model}</Link>
              </li>
            ))}
          </ul>
          <Link to={`/${section}/new?manufacturer=${state.slug}`} className="btn-secondary btn-small">
            + Add a {labels.singular}
          </Link>
        </section>
      )}

      <LeaveConfirmation blocker={blocker} />
    </div>
  );
}
