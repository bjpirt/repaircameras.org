import { useEffect, useRef } from "react";
import { useDraft } from "../drafts/DraftContext";
import { useSession } from "../session";
import type { ContentSource } from "../services/github";

// Loads a record into an editor, from the draft so it includes changes saved
// earlier in it. Reads from wherever the draft was when the editor opened:
// saving the first change starts a draft, which shouldn't reload the record.
export function useRecordLoader<T>(
  id: string,
  fetch: (token: string, source: ContentSource, id: string) => Promise<T>,
  onLoad: (record: T) => void,
  onError: (error: string) => void,
) {
  const { token } = useSession();
  const { source } = useDraft();
  const sourceRef = useRef(source);
  const handlers = useRef({ fetch, onLoad, onError });

  useEffect(() => {
    let cancelled = false;
    const { fetch, onLoad, onError } = handlers.current;
    fetch(token, sourceRef.current, id)
      .then((record) => !cancelled && onLoad(record))
      .catch((err) => !cancelled && onError(err instanceof Error ? err.message : "Failed to load"));
    return () => {
      cancelled = true;
    };
  }, [token, id]);
}
