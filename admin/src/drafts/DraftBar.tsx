import { useState } from "react";
import { config } from "../config";
import { useSession } from "../session";
import { useDraft } from "./DraftContext";
import { changeSubjects, summarizeDraft } from "./draftSummary";
import "./DraftBar.css";

// Shows the contributor's draft above every page: what's in it, and a way to
// submit it for review as one pull request
export default function DraftBar() {
  const { username } = useSession();
  const {
    draft,
    commitMessages,
    hasUnsavedEdits,
    progress,
    submitted,
    dismissSubmitted,
    submit,
    discard,
  } = useDraft();
  const [title, setTitle] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [confirmingDiscard, setConfirmingDiscard] = useState(false);

  if (submitted) {
    return (
      <div className="draft-bar draft-bar--submitted" role="status">
        <span>
          Submitted for review as{" "}
          <a href={submitted.html_url} target="_blank" rel="noopener noreferrer">
            pull request #{submitted.number}
          </a>
          . Thank you!
        </span>
        <button type="button" className="btn-secondary btn-small" onClick={dismissSubmitted}>
          Dismiss
        </button>
      </div>
    );
  }

  if (!draft) return null;

  const changes = changeSubjects(commitMessages);
  const summary = summarizeDraft(commitMessages, username);
  const isSubmitting = title !== null;

  const handleSubmit = async () => {
    setError(null);
    try {
      await submit(title?.trim() || summary.title, summary.body);
      setTitle(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to submit");
    }
  };

  return (
    <div className="draft-bar" aria-label="Your draft">
      <div className="draft-bar-header">
        <strong>
          Your draft: {changes.length} {changes.length === 1 ? "change" : "changes"}
        </strong>
        <a
          href={`https://github.com/${draft.forkOwner}/${config.repoName}/tree/${draft.branchName}`}
          target="_blank"
          rel="noopener noreferrer"
          className="draft-bar-branch"
        >
          {draft.branchName}
        </a>
        <div className="draft-bar-actions">
          {!isSubmitting && (
            <>
              <button
                type="button"
                className="btn-primary"
                disabled={hasUnsavedEdits || progress !== null}
                title={hasUnsavedEdits ? "Save your changes to the draft first" : undefined}
                onClick={() => setTitle(summary.title)}
              >
                Submit for review
              </button>
              <button type="button" className="btn-secondary" onClick={() => setConfirmingDiscard(true)}>
                Discard draft
              </button>
            </>
          )}
        </div>
      </div>

      {changes.length > 0 && (
        <ul className="draft-bar-changes">
          {changes.map((change) => (
            <li key={change}>{change}</li>
          ))}
        </ul>
      )}

      {isSubmitting && (
        <div className="draft-bar-submit">
          <label>
            Pull request title
            <input type="text" value={title} onChange={(e) => setTitle(e.target.value)} />
          </label>
          <div className="draft-bar-actions">
            <button type="button" className="btn-primary" disabled={progress !== null} onClick={handleSubmit}>
              {progress ?? "Open pull request"}
            </button>
            <button type="button" className="btn-secondary" onClick={() => setTitle(null)}>
              Cancel
            </button>
          </div>
        </div>
      )}

      {error && <div className="save-error">{error}</div>}

      {confirmingDiscard && (
        <div className="draft-bar-confirm" role="alertdialog" aria-label="Discard draft?">
          <p>
            Discard this draft? Its changes stay on the branch on GitHub but won't be submitted, and
            your next save starts a new draft.
          </p>
          <div className="draft-bar-actions">
            <button
              type="button"
              className="btn-danger"
              onClick={() => {
                discard();
                setConfirmingDiscard(false);
              }}
            >
              Discard draft
            </button>
            <button type="button" className="btn-secondary" onClick={() => setConfirmingDiscard(false)}>
              Keep it
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
