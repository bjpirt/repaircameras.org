import { useEffect } from "react";
import { useBlocker } from "react-router";
import { useDraft } from "../drafts/DraftContext";

// While an editor has changes it hasn't saved to the draft: warn before the
// tab closes, hold in-app navigation for confirmation, and stop the draft
// being submitted without them
export function useUnsavedEdits(isDirty: boolean) {
  const { setHasUnsavedEdits } = useDraft();

  useEffect(() => {
    setHasUnsavedEdits(isDirty);
    if (!isDirty) return;

    const warn = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [isDirty, setHasUnsavedEdits]);

  // Leaving the editor discards its unsaved changes either way
  useEffect(() => () => setHasUnsavedEdits(false), [setHasUnsavedEdits]);

  return useBlocker(isDirty);
}
