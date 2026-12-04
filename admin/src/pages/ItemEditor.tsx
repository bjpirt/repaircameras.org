import { useCallback, useEffect, useMemo, useReducer, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router";
import { itemPath, manufacturerPath, SECTION_LABELS, type Section } from "@shared/sections";
import { useContentIndex } from "../content/ContentIndexContext";
import { takenSlugs } from "../content/takenSlugs";
import { useDraft } from "../drafts/DraftContext";
import { useUnsavedEdits } from "../hooks/useUnsavedEdits";
import { useSession } from "../session";
import { lookUpArchiveItem, parseArchiveIdentifier, siteIdForIdentifier } from "../services/archive";
import { itemPageChanges, pathExists, type NewLinkEntry } from "../services/github-content";
import AliasesEditor from "../components/AliasesEditor";
import EditorMessages from "../components/EditorMessages";
import LeaveConfirmation from "../components/LeaveConfirmation";
import LinkCreator from "../components/LinkCreator";
import ManufacturerChooser from "../components/ManufacturerChooser";
import NewFileForm from "../components/NewFileForm";
import ResourcePicker from "../components/ResourcePicker";
import TroubleshootingEditor from "../components/TroubleshootingEditor";
import {
  buildAndValidate,
  createInitialState,
  itemEditorReducer,
  type ItemEditorState,
} from "./itemEditorReducer";
import { useItemLoader } from "./useItemLoader";

const completeNewLinks = (state: ItemEditorState): NewLinkEntry[] =>
  state.newLinks.flatMap(({ id, title, url, description, thumbnailBlob }) =>
    thumbnailBlob ? [{ id, title, url, description, thumbnailBlob }] : [],
  );

// Edits an existing camera or lens page, or creates a new one
export default function ItemEditor({ section }: { section: Section }) {
  const { manufacturer: manufacturerParam, model: modelParam } = useParams();
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const { token } = useSession();
  const { source, saveChanges, progress } = useDraft();
  const contentIndex = useContentIndex();
  const index = contentIndex.status === "ready" ? contentIndex.index : null;
  const labels = SECTION_LABELS[section];

  const existing =
    manufacturerParam && modelParam ? { manufacturerSlug: manufacturerParam, slug: modelParam } : null;

  const sectionManufacturers = useMemo(
    () => index?.manufacturers.filter((m) => m.section === section) ?? [],
    [index, section],
  );
  const preselected = sectionManufacturers.find((m) => m.slug === searchParams.get("manufacturer"));

  const [state, dispatch] = useReducer(
    itemEditorReducer,
    null,
    () => createInitialState(section, existing),
  );

  // A manufacturer chosen from its own page arrives once the index has loaded
  useEffect(() => {
    if (state.isNew && preselected && !state.manufacturerSlug) {
      dispatch({ type: "CHOOSE_MANUFACTURER", slug: preselected.slug, name: preselected.name });
    }
  }, [state.isNew, state.manufacturerSlug, preselected]);

  useItemLoader(existing ? { section, ...existing } : null, dispatch);
  const blocker = useUnsavedEdits(state.isDirty);

  // After creating a page, carry on editing it at its own address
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
    const item = { section, manufacturerSlug: state.manufacturerSlug, slug: state.slug };
    try {
      // The index can be behind the draft, so check GitHub before creating
      if (state.isNew && (await pathExists(token, source, itemPath(section, item.manufacturerSlug, item.slug)))) {
        throw new Error(`There's already a page at ${item.manufacturerSlug}/${item.slug}`);
      }
      if (result.newManufacturer && (await pathExists(token, source, manufacturerPath(section, item.manufacturerSlug)))) {
        throw new Error(`There's already a manufacturer at "${item.manufacturerSlug}"; choose it from the list`);
      }

      const name = `${result.page.manufacturer} ${result.page.model}`;
      const subject = `${state.isNew ? "Add" : "Update"} ${labels.singular}: ${name}`;
      await saveChanges(
        itemPageChanges({
          item,
          page: result.page,
          newLinks: completeNewLinks(state),
          newFiles: result.newFiles,
          newManufacturer: result.newManufacturer,
        }),
        // Notes in the message body reach the reviewer via the pull request
        [subject, ...result.notes].join("\n\n"),
      );

      dispatch({ type: "SAVE_SUCCESS", saved: result.page });
      if (state.isNew) setCreatedPath(`/${section}/${item.manufacturerSlug}/${item.slug}`);
    } catch (err) {
      dispatch({ type: "SET_ERROR", error: err instanceof Error ? err.message : "Failed to save" });
    }
  }, [state, index, section, token, source, saveChanges, labels.singular]);

  // Fill in a new file's details from its Internet Archive link. A file the
  // site already has is listed instead of added again.
  const handleLookUp = async (position: number) => {
    const identifier = parseArchiveIdentifier(state.newFiles[position].archiveInput);
    if (!identifier) {
      dispatch({ type: "LOOKUP_FAILED", index: position, error: "That doesn't look like an Internet Archive link" });
      return;
    }
    const suggestedId = siteIdForIdentifier(identifier);
    if (takenSlugs(index, section).files.has(suggestedId)) {
      dispatch({ type: "USE_EXISTING_FILE", index: position, fileId: suggestedId });
      return;
    }

    dispatch({ type: "LOOKUP_START", index: position });
    try {
      const entry = await lookUpArchiveItem(identifier);
      dispatch({ type: "LOOKUP_FOUND", index: position, entry, suggestedId });
    } catch (err) {
      const error = err instanceof Error ? err.message : "Lookup failed";
      dispatch({ type: "LOOKUP_FAILED", index: position, error });
    }
  };

  if (state.loading) {
    return <div className="loading">Loading {labels.singular}...</div>;
  }

  if (state.error && !state.isNew && !state.model) {
    return (
      <div className="error-screen">
        <p>{state.error}</p>
        <Link to={`/${section}`}>Back to {labels.pluralTitle.toLowerCase()}</Link>
      </div>
    );
  }

  return (
    <div className="editor-page">
      <div className="editor-header">
        <Link to={`/${section}`} className="back-link">
          Back to {labels.pluralTitle.toLowerCase()}
        </Link>
        <h2>{state.isNew ? `New ${labels.singular} page` : `Edit ${labels.singular} page`}</h2>
        <div className="editor-header-actions">
          <button onClick={handleSave} disabled={state.saving} className="btn-primary">
            {state.saving ? "Saving..." : "Save to draft"}
          </button>
        </div>
      </div>

      <div className="editor-status">
        {state.isDirty ? (
          <span className="status-dirty">Unsaved changes</span>
        ) : state.saveSuccess ? (
          <span className="status-clean">Saved to your draft</span>
        ) : null}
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
        {state.isNew ? (
          <ManufacturerChooser
            manufacturers={sectionManufacturers}
            selectedSlug={state.manufacturerSlug}
            isNewManufacturer={state.isNewManufacturer}
            newName={state.manufacturer}
            newSlug={state.manufacturerSlug}
            onChoose={(m) => dispatch({ type: "CHOOSE_MANUFACTURER", slug: m.slug, name: m.name })}
            onStartNew={() => dispatch({ type: "START_NEW_MANUFACTURER" })}
            onNewNameChange={(name) => dispatch({ type: "SET_NEW_MANUFACTURER_NAME", name })}
            onNewSlugChange={(value) => dispatch({ type: "SET_FIELD", field: "manufacturerSlug", value })}
          />
        ) : (
          <p className="item-editor-manufacturer">
            Manufacturer:{" "}
            <Link to={`/${section}/${state.manufacturerSlug}`}>{state.manufacturer}</Link>
          </p>
        )}

        <div className="field-group">
          <label>
            Model
            <input
              type="text"
              value={state.model}
              onChange={(e) => dispatch({ type: "SET_FIELD", field: "model", value: e.target.value })}
            />
          </label>
          {state.isNew && (
            <>
              <label>
                Page address
                <input
                  type="text"
                  value={state.slug}
                  onChange={(e) => dispatch({ type: "SET_FIELD", field: "slug", value: e.target.value })}
                  placeholder="e.g. mx"
                />
              </label>
              <div className="slug-preview">
                /{section}/{state.manufacturerSlug || "…"}/{state.slug || "…"}/ — this can't be changed later
              </div>
            </>
          )}
        </div>

        <h4>Also known as</h4>
        <AliasesEditor
          aliases={state.aliases}
          onAdd={(alias) => dispatch({ type: "ADD_ALIAS", alias })}
          onRemove={(alias) => dispatch({ type: "REMOVE_ALIAS", alias })}
        />
      </section>

      <section className="editor-section">
        <h3>Description</h3>
        <textarea
          className="editor-textarea"
          aria-label="Description"
          value={state.body}
          onChange={(e) => dispatch({ type: "SET_FIELD", field: "body", value: e.target.value })}
          rows={8}
          placeholder={`${labels.title} description (markdown)...`}
        />
      </section>

      <section className="editor-section">
        <h3>Files</h3>
        <ResourcePicker
          resources={index?.files ?? []}
          selectedIds={state.relatedArchives}
          placeholder="Search files on the site..."
          onAdd={(fileId) => dispatch({ type: "ADD_RELATED_ARCHIVE", fileId })}
          onRemove={(fileId) => dispatch({ type: "REMOVE_RELATED_ARCHIVE", fileId })}
        />
        {state.newFiles.map((file, i) => (
          <NewFileForm
            key={i}
            file={file}
            index={i}
            onUpdate={(field, value) => dispatch({ type: "UPDATE_NEW_FILE", index: i, field, value })}
            onLookUp={() => handleLookUp(i)}
            onSetThumbnail={(blob, preview) => dispatch({ type: "SET_NEW_FILE_THUMBNAIL", index: i, blob, preview })}
            onRemove={() => dispatch({ type: "REMOVE_NEW_FILE", index: i })}
          />
        ))}
        <div className="editor-add-buttons">
          <button type="button" className="btn-secondary btn-small" onClick={() => dispatch({ type: "ADD_NEW_FILE", source: "archive" })}>
            + Add a file from the Internet Archive
          </button>
          <button type="button" className="btn-secondary btn-small" onClick={() => dispatch({ type: "ADD_NEW_FILE", source: "shared" })}>
            + Add a file shared elsewhere
          </button>
        </div>
      </section>

      <section className="editor-section">
        <h3>Troubleshooting</h3>
        <TroubleshootingEditor
          entries={state.troubleshooting}
          onUpdate={(index, field, value) => dispatch({ type: "UPDATE_TROUBLESHOOTING", index, field, value })}
          onRemove={(index) => dispatch({ type: "REMOVE_TROUBLESHOOTING", index })}
          onAdd={() => dispatch({ type: "ADD_TROUBLESHOOTING" })}
        />
      </section>

      <LeaveConfirmation blocker={blocker} />
    </div>
  );
}
