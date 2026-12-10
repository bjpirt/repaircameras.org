import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router";
import type { SeriesFile } from "@shared/recordFiles";
import { useContentIndex } from "../content/ContentIndexContext";
import { useDraft } from "../drafts/DraftContext";
import { useUnsavedEdits } from "../hooks/useUnsavedEdits";
import { useSession } from "../session";
import { fetchSeriesRecord, seriesRecordChanges } from "../services/github-content";
import EditorMessages from "../components/EditorMessages";
import LeaveConfirmation from "../components/LeaveConfirmation";

// Problems with a publication before it's saved
export const publicationErrors = (series: Pick<SeriesFile, "title">): string[] =>
  series.title.trim() ? [] : ["Title is required"];

// Edits a publication (a periodical such as a journal): the title, description
// and cover from its series record (data/series/{id}.md). The importer's fields
// in the record are kept as they are, and new series are made with the
// importer, which needs them. Its issues are documents in the library.
export default function PublicationEditor() {
  const { id = "" } = useParams();
  const { token } = useSession();
  const { source, saveChanges, progress } = useDraft();
  const contentIndex = useContentIndex();
  const index = contentIndex.status === "ready" ? contentIndex.index : null;

  const [series, setSeries] = useState<SeriesFile | null>(null);
  const [status, setStatus] = useState<"loading" | "ready" | "saving">("loading");
  const [isDirty, setIsDirty] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [validationErrors, setValidationErrors] = useState<string[]>([]);
  const [saveSuccess, setSaveSuccess] = useState(false);
  const blocker = useUnsavedEdits(isDirty);

  const sourceRef = useRef(source);
  useEffect(() => {
    let cancelled = false;
    fetchSeriesRecord(token, sourceRef.current, id)
      .then((loaded) => {
        if (cancelled) return;
        setSeries(loaded);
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
  }, [token, id]);

  if (status === "loading") return <div className="loading">Loading publication...</div>;
  if (!series) {
    return (
      <div className="error-screen">
        <p>{error}</p>
        <Link to="/publications">Back to publications</Link>
      </div>
    );
  }

  const edit = (changes: Partial<Pick<SeriesFile, "title" | "body" | "cover">>) => {
    setSeries({ ...series, ...changes });
    setIsDirty(true);
    setSaveSuccess(false);
  };

  const handleSave = async () => {
    const cleaned = { ...series, title: series.title.trim(), cover: series.cover || undefined };
    const errors = publicationErrors(cleaned);
    if (errors.length > 0) {
      setValidationErrors(errors);
      return;
    }

    setValidationErrors([]);
    setError(null);
    setStatus("saving");
    try {
      await saveChanges(seriesRecordChanges(id, cleaned), `Update publication: ${cleaned.title}`);
      setIsDirty(false);
      setSaveSuccess(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save");
    } finally {
      setStatus("ready");
    }
  };

  // Its issues, oldest first, for choosing a cover and linking to them
  const issues = (index?.files ?? [])
    .filter((file) => file.publication === id)
    .sort((a, b) => (a.date ?? "").localeCompare(b.date ?? ""));

  return (
    <div className="editor-page">
      <div className="editor-header">
        <Link to="/publications" className="back-link">
          Back to publications
        </Link>
        <h2>Edit publication</h2>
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
            <input type="text" value={series.title} onChange={(e) => edit({ title: e.target.value })} />
          </label>
          <label>
            Description
            <textarea rows={3} value={series.body} onChange={(e) => edit({ body: e.target.value })} />
          </label>
          {issues.length > 0 && (
            <label>
              Cover
              <select value={series.cover ?? ""} onChange={(e) => edit({ cover: e.target.value || undefined })}>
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
          Issues are documents in the library, given this series and their issue date in the library app.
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
