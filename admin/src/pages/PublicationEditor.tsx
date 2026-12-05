import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { PublicationEntrySchema, type PublicationEntry } from "@shared/schemas/publication";
import { slugify } from "@shared/slug";
import { useContentIndex } from "../content/ContentIndexContext";
import { slugErrors } from "../content/slugErrors";
import { useDraft } from "../drafts/DraftContext";
import { useUnsavedEdits } from "../hooks/useUnsavedEdits";
import { useSession } from "../session";
import {
  fetchPublicationEntry,
  pathExists,
  publicationEntryChanges,
  publicationEntryPath,
} from "../services/github-content";
import EditorMessages from "../components/EditorMessages";
import LeaveConfirmation from "../components/LeaveConfirmation";

const EMPTY: PublicationEntry = { title: "", description: "" };

// Problems with a publication before it's saved; a new one also needs a free id
export function publicationErrors(
  entry: PublicationEntry,
  newId: string | null,
  takenIds: Set<string>,
): string[] {
  const result = PublicationEntrySchema.safeParse(entry);
  return [
    ...(result.success ? [] : result.error.issues.map((issue) => issue.message)),
    ...(newId === null ? [] : slugErrors("Address", newId)),
    ...(newId !== null && takenIds.has(newId) ? [`There's already a publication at "${newId}"`] : []),
  ];
}

// Edits a publication (a run of issues such as a journal), or creates one at
// /publications/new. Its issues are files, given the publication in the file
// editor.
export default function PublicationEditor() {
  const { id: idParam } = useParams();
  const isNew = idParam === undefined;
  const navigate = useNavigate();
  const { token } = useSession();
  const { source, saveChanges, progress } = useDraft();
  const contentIndex = useContentIndex();
  const index = contentIndex.status === "ready" ? contentIndex.index : null;

  const [entry, setEntry] = useState<PublicationEntry>(EMPTY);
  const [newId, setNewId] = useState({ value: "", edited: false });
  const [status, setStatus] = useState<"loading" | "ready" | "saving">(isNew ? "ready" : "loading");
  const [isDirty, setIsDirty] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [validationErrors, setValidationErrors] = useState<string[]>([]);
  const [saveSuccess, setSaveSuccess] = useState(false);
  const [createdPath, setCreatedPath] = useState<string | null>(null);
  const blocker = useUnsavedEdits(isDirty);
  const id = idParam ?? newId.value;

  const sourceRef = useRef(source);
  useEffect(() => {
    if (!idParam) return;
    let cancelled = false;
    fetchPublicationEntry(token, sourceRef.current, idParam)
      .then((loaded) => {
        if (cancelled) return;
        setEntry(loaded);
        setStatus("ready");
      })
      .catch((err) => {
        if (cancelled) return;
        setError(err instanceof Error ? err.message : "Failed to load");
        setStatus("ready");
      });
    return () => {
      cancelled = true;
    };
  }, [token, idParam]);

  useEffect(() => {
    if (createdPath && !isDirty) navigate(createdPath, { replace: true });
  }, [createdPath, isDirty, navigate]);

  const edit = (changes: Partial<PublicationEntry>) => {
    setEntry((current) => ({ ...current, ...changes }));
    if (isNew && changes.title !== undefined && !newId.edited) {
      setNewId({ value: slugify(changes.title), edited: false });
    }
    setIsDirty(true);
    setSaveSuccess(false);
  };

  const handleSave = async () => {
    const cleaned = { ...entry, cover: entry.cover || undefined };
    const takenIds = new Set(index?.publications.map((p) => p.id));
    const errors = publicationErrors(cleaned, isNew ? id : null, takenIds);
    if (errors.length > 0) {
      setValidationErrors(errors);
      return;
    }

    setValidationErrors([]);
    setError(null);
    setStatus("saving");
    try {
      if (isNew && (await pathExists(token, source, publicationEntryPath(id)))) {
        throw new Error(`There's already a publication at "${id}"`);
      }
      await saveChanges(
        publicationEntryChanges(id, cleaned),
        `${isNew ? "Add" : "Update"} publication: ${cleaned.title}`,
      );
      setIsDirty(false);
      setSaveSuccess(true);
      if (isNew) setCreatedPath(`/publications/${id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save");
    } finally {
      setStatus("ready");
    }
  };

  if (status === "loading") return <div className="loading">Loading publication...</div>;
  if (error && !isNew && !entry.title) {
    return (
      <div className="error-screen">
        <p>{error}</p>
        <Link to="/publications">Back to publications</Link>
      </div>
    );
  }

  // Its issues, oldest first, for choosing a cover and linking to their editors
  const issues = (index?.files ?? [])
    .filter((file) => file.publication === id)
    .sort((a, b) => (a.date ?? "").localeCompare(b.date ?? ""));

  return (
    <div className="editor-page">
      <div className="editor-header">
        <Link to="/publications" className="back-link">
          Back to publications
        </Link>
        <h2>{isNew ? "New publication" : "Edit publication"}</h2>
        <div className="editor-header-actions">
          <button onClick={handleSave} disabled={status === "saving"} className="btn-primary">
            {status === "saving" ? "Saving..." : "Save to draft"}
          </button>
        </div>
      </div>

      <EditorMessages
        error={error}
        validationErrors={validationErrors}
        saveSuccess={saveSuccess}
        progress={progress}
        onClearSaveSuccess={() => setSaveSuccess(false)}
      />

      <section className="editor-section">
        <div className="field-group">
          <label>
            Title
            <input type="text" value={entry.title} onChange={(e) => edit({ title: e.target.value })} />
          </label>
          {isNew && (
            <>
              <label>
                Address
                <input
                  type="text"
                  value={newId.value}
                  placeholder="e.g. spt-journal"
                  onChange={(e) => {
                    setNewId({ value: e.target.value, edited: true });
                    setIsDirty(true);
                  }}
                />
              </label>
              <div className="slug-preview">/publications/{newId.value || "…"}/ — this can't be changed later</div>
            </>
          )}
          <label>
            Description
            <textarea rows={3} value={entry.description} onChange={(e) => edit({ description: e.target.value })} />
          </label>
          {issues.length > 0 && (
            <label>
              Cover
              <select value={entry.cover ?? ""} onChange={(e) => edit({ cover: e.target.value || undefined })}>
                <option value="">The first issue</option>
                {issues.map((issue) => (
                  <option key={issue.id} value={issue.id}>
                    {issue.title}
                  </option>
                ))}
              </select>
            </label>
          )}
        </div>
      </section>

      <section className="editor-section">
        <h3>Issues</h3>
        <p className="field-hint-neutral">
          Issues are files on the Internet Archive. To add one, open the file and choose this
          publication with its date.
        </p>
        {issues.length > 0 && (
          <ul className="manufacturer-models">
            {issues.map((issue) => (
              <li key={issue.id}>
                <Link to={`/files/${issue.id}`}>{issue.title}</Link>
              </li>
            ))}
          </ul>
        )}
      </section>

      <LeaveConfirmation blocker={blocker} />
    </div>
  );
}
