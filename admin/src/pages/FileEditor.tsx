import { useCallback, useEffect, useMemo, useReducer, useRef, useState } from "react";
import { Link, useParams } from "react-router";
import type { IndexedItem } from "@shared/contentIndex";
import { formatFileSize } from "@shared/formatSize";
import { SECTION_LABELS } from "@shared/sections";
import { useContentIndex } from "../content/ContentIndexContext";
import { useDraft } from "../drafts/DraftContext";
import { useUnsavedEdits } from "../hooks/useUnsavedEdits";
import { useSession } from "../session";
import { lookUpArchiveItem, parseArchiveIdentifier } from "../services/archive";
import { fetchIaEntry, fileUsageChanges, iaEntryChanges, type ItemRef } from "../services/github-content";
import EditorMessages from "../components/EditorMessages";
import LeaveConfirmation from "../components/LeaveConfirmation";
import ResourcePicker from "../components/ResourcePicker";
import ThumbnailInput from "../components/ThumbnailInput";
import {
  buildAndValidate,
  createInitialState,
  fileEditorReducer,
  isWaitingForUpload,
  itemKey,
  pagesListingFile,
  type FileField,
} from "./fileEditorReducer";

const toRef = ({ section, manufacturerSlug, slug }: IndexedItem): ItemRef => ({ section, manufacturerSlug, slug });

// Edits an Internet Archive file entry and which camera and lens pages list it
export default function FileEditor() {
  const { id = "" } = useParams();
  const { token } = useSession();
  const { source, saveChanges, progress } = useDraft();
  const contentIndex = useContentIndex();
  const index = contentIndex.status === "ready" ? contentIndex.index : null;
  const [state, dispatch] = useReducer(fileEditorReducer, id, createInitialState);
  const blocker = useUnsavedEdits(state.isDirty);
  const [uploadedLink, setUploadedLink] = useState("");

  const sourceRef = useRef(source);
  useEffect(() => {
    let cancelled = false;
    fetchIaEntry(token, sourceRef.current, id)
      .then((entry) => !cancelled && dispatch({ type: "LOAD_ENTRY", entry }))
      .catch((err) => !cancelled && dispatch({ type: "SET_ERROR", error: err instanceof Error ? err.message : "Failed to load" }));
    return () => {
      cancelled = true;
    };
  }, [token, id]);

  // Every page that could list the file, labelled for searching
  const items = useMemo(() => index?.items ?? [], [index]);
  const labelOf = (item: ItemRef) => {
    const found = items.find((i) => itemKey(i) === itemKey(item));
    const name = found ? `${found.manufacturer} ${found.model}` : `${item.manufacturerSlug} ${item.slug}`;
    return `${name} (${SECTION_LABELS[item.section].singular})`;
  };
  const currentPages = items.filter((item) => item.relatedArchives.includes(id)).map(toRef);
  const listedOn = pagesListingFile(currentPages, state);

  const handleLookUp = async () => {
    const identifier = parseArchiveIdentifier(uploadedLink);
    if (!identifier) {
      dispatch({ type: "LOOKUP_FAILED", error: "That doesn't look like an Internet Archive link" });
      return;
    }
    dispatch({ type: "LOOKUP_START" });
    try {
      dispatch({ type: "LOOKUP_FOUND", entry: await lookUpArchiveItem(identifier) });
    } catch (err) {
      dispatch({ type: "LOOKUP_FAILED", error: err instanceof Error ? err.message : "Lookup failed" });
    }
  };

  const handleSave = useCallback(async () => {
    const result = buildAndValidate(state);
    if ("errors" in result) {
      dispatch({ type: "SET_VALIDATION_ERRORS", errors: result.errors });
      return;
    }

    dispatch({ type: "SAVE_START" });
    try {
      const usage = await fileUsageChanges(token, source, id, { attach: state.attach, detach: state.detach });
      await saveChanges(
        [...iaEntryChanges(id, result.entry, state.thumbnailBlob), ...usage],
        `Update file: ${result.entry.title}`,
      );
      dispatch({ type: "SAVE_SUCCESS" });
    } catch (err) {
      dispatch({ type: "SET_ERROR", error: err instanceof Error ? err.message : "Failed to save" });
    }
  }, [state, token, source, id, saveChanges]);

  if (state.loading) return <div className="loading">Loading file...</div>;
  if (state.error && !state.fields.title) {
    return (
      <div className="error-screen">
        <p>{state.error}</p>
        <Link to="/files">Back to files</Link>
      </div>
    );
  }

  const field = (name: FileField, label: string, placeholder?: string) => (
    <label>
      {label}
      <input
        type="text"
        value={state.fields[name]}
        placeholder={placeholder}
        onChange={(e) => dispatch({ type: "SET_FIELD", field: name, value: e.target.value })}
      />
    </label>
  );

  return (
    <div className="editor-page">
      <div className="editor-header">
        <Link to="/files" className="back-link">
          Back to files
        </Link>
        <h2>Edit file</h2>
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
          {field("title", "Title")}
          <label>
            Description
            <textarea
              rows={3}
              value={state.fields.description}
              onChange={(e) => dispatch({ type: "SET_FIELD", field: "description", value: e.target.value })}
            />
          </label>
          <ThumbnailInput
            label="New thumbnail (optional)"
            preview={state.thumbnailPreview}
            onChange={(blob, preview) => dispatch({ type: "SET_THUMBNAIL", blob, preview })}
          />
        </div>
      </section>

      <section className="editor-section">
        <h3>On the Internet Archive</h3>
        {isWaitingForUpload(state) && (
          <div className="validation-errors">
            This file is waiting to be uploaded. Once it's on the Internet Archive, paste its link
            below to fill in where it lives. The site won't build until then.
          </div>
        )}
        <div className="field-group">
          <label>
            Internet Archive link
            <div className="new-file-lookup">
              <input
                type="text"
                value={uploadedLink}
                placeholder="https://archive.org/details/..."
                onChange={(e) => setUploadedLink(e.target.value)}
              />
              <button
                type="button"
                className="btn-secondary btn-small"
                disabled={state.lookup === "looking-up" || !uploadedLink.trim()}
                onClick={handleLookUp}
              >
                {state.lookup === "looking-up" ? "Looking up..." : "Look up"}
              </button>
            </div>
          </label>
          {state.lookupError && <p className="field-error">{state.lookupError}</p>}
          {field("identifier", "Identifier", "e.g. repaircameras-pentax-mx-service-manual")}
          {field("file", "PDF file name", "e.g. pentax-mx-service-manual.pdf")}
          {state.size !== undefined && <p className="field-hint-neutral">Size: {formatFileSize(state.size)}</p>}
        </div>
      </section>

      {(index?.publications.length ?? 0) > 0 && (
        <section className="editor-section">
          <h3>Publication issue</h3>
          <div className="field-group">
            <label>
              Publication
              <select
                value={state.fields.publication}
                onChange={(e) => dispatch({ type: "SET_FIELD", field: "publication", value: e.target.value })}
              >
                <option value="">Not part of a publication</option>
                {index?.publications.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.title}
                  </option>
                ))}
              </select>
            </label>
            {state.fields.publication && (
              <>
                {field("date", "Date", "YYYY-MM")}
                {field("issue", "Issue", "e.g. May-June")}
              </>
            )}
          </div>
        </section>
      )}

      <section className="editor-section">
        <h3>Listed on</h3>
        <ResourcePicker
          resources={items.map((item) => ({ id: itemKey(item), title: labelOf(toRef(item)) }))}
          selectedIds={listedOn.map(itemKey)}
          placeholder="Search cameras and lenses to list it on..."
          onAdd={(key) => {
            const item = items.find((i) => itemKey(i) === key);
            if (item) dispatch({ type: "ATTACH", item: toRef(item) });
          }}
          onRemove={(key) => {
            const item = listedOn.find((i) => itemKey(i) === key);
            if (item) dispatch({ type: "DETACH", item });
          }}
        />
      </section>

      <LeaveConfirmation blocker={blocker} />
    </div>
  );
}
