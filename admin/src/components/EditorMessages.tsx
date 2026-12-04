import { useEffect } from "react";

interface Props {
  error: string | null;
  validationErrors: string[];
  saveSuccess: boolean;
  // A step of a save in progress, e.g. "Uploading files..."
  progress: string | null;
  onClearSaveSuccess: () => void;
}

export default function EditorMessages({
  error,
  validationErrors,
  saveSuccess,
  progress,
  onClearSaveSuccess,
}: Props) {
  useEffect(() => {
    if (!saveSuccess) return;
    const timer = setTimeout(onClearSaveSuccess, 5000);
    return () => clearTimeout(timer);
  }, [saveSuccess, onClearSaveSuccess]);

  return (
    <>
      {error && <div className="save-error">{error}</div>}

      {validationErrors.length > 0 && (
        <div className="validation-errors">
          <strong>Please fix the following:</strong>
          <ul>
            {validationErrors.map((err, i) => (
              <li key={i}>{err}</li>
            ))}
          </ul>
        </div>
      )}

      {saveSuccess && (
        <div className="save-success">
          Saved to your draft. Submit the draft for review when you're ready.
        </div>
      )}

      {progress && <div className="editor-progress">{progress}</div>}
    </>
  );
}
