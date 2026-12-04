import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router";
import { LinkEntrySchema, type LinkEntry } from "@shared/schemas/link";
import { useDraft } from "../drafts/DraftContext";
import { useUnsavedEdits } from "../hooks/useUnsavedEdits";
import { useSession } from "../session";
import { fetchLinkEntry, linkEntryChanges } from "../services/github-content";
import EditorMessages from "../components/EditorMessages";
import LeaveConfirmation from "../components/LeaveConfirmation";
import ThumbnailInput from "../components/ThumbnailInput";

const EMPTY: LinkEntry = { title: "", url: "", description: "" };

// Edits an external link (a video, article or guide) and its thumbnail
export default function LinkEditor() {
  const { id = "" } = useParams();
  const { token } = useSession();
  const { source, saveChanges, progress } = useDraft();

  const [link, setLink] = useState<LinkEntry>(EMPTY);
  const [thumbnail, setThumbnail] = useState<{ blob: Blob; preview: string } | null>(null);
  const [status, setStatus] = useState<"loading" | "ready" | "saving">("loading");
  const [isDirty, setIsDirty] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [validationErrors, setValidationErrors] = useState<string[]>([]);
  const [saveSuccess, setSaveSuccess] = useState(false);
  const blocker = useUnsavedEdits(isDirty);

  const sourceRef = useRef(source);
  useEffect(() => {
    let cancelled = false;
    fetchLinkEntry(token, sourceRef.current, id)
      .then((entry) => {
        if (cancelled) return;
        setLink(entry);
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

  const edit = (changes: Partial<LinkEntry>) => {
    setLink((current) => ({ ...current, ...changes }));
    setIsDirty(true);
    setSaveSuccess(false);
  };

  const handleSave = async () => {
    const result = LinkEntrySchema.safeParse(link);
    if (!result.success) {
      setValidationErrors(result.error.issues.map((issue) => issue.message));
      return;
    }

    setValidationErrors([]);
    setError(null);
    setStatus("saving");
    try {
      await saveChanges(linkEntryChanges(id, result.data, thumbnail?.blob ?? null), `Update link: ${result.data.title}`);
      setIsDirty(false);
      setSaveSuccess(true);
      setThumbnail(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save");
    } finally {
      setStatus("ready");
    }
  };

  if (status === "loading") return <div className="loading">Loading link...</div>;
  if (error && !link.title) {
    return (
      <div className="error-screen">
        <p>{error}</p>
        <Link to="/links">Back to links</Link>
      </div>
    );
  }

  return (
    <div className="editor-page">
      <div className="editor-header">
        <Link to="/links" className="back-link">
          Back to links
        </Link>
        <h2>Edit link</h2>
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
            <input type="text" value={link.title} onChange={(e) => edit({ title: e.target.value })} />
          </label>
          <label>
            URL
            <input type="text" value={link.url} onChange={(e) => edit({ url: e.target.value })} />
          </label>
          <label>
            Description
            <textarea rows={3} value={link.description} onChange={(e) => edit({ description: e.target.value })} />
          </label>
          <ThumbnailInput
            label="New thumbnail (optional)"
            preview={thumbnail?.preview ?? null}
            onChange={(blob, preview) => {
              setThumbnail({ blob, preview });
              setIsDirty(true);
            }}
          />
        </div>
      </section>

      <LeaveConfirmation blocker={blocker} />
    </div>
  );
}
