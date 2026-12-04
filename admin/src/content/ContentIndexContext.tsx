import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import type { ContentIndex } from "@shared/contentIndex";

// The summary of all site content published with each build (see
// lib/contentIndex.ts). In development, Vite serves the copy from the last
// local site build.
export const CONTENT_INDEX_URL = "/admin/content-index.json";

export type ContentIndexState =
  | { status: "loading" }
  | { status: "ready"; index: ContentIndex }
  | { status: "error"; message: string };

const ContentIndexContext = createContext<ContentIndexState | null>(null);

export async function fetchContentIndex(): Promise<ContentIndex> {
  const res = await fetch(CONTENT_INDEX_URL);
  if (!res.ok) throw new Error(`Couldn't load the list of site content (${res.status})`);
  return res.json();
}

export function ContentIndexProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<ContentIndexState>({ status: "loading" });

  useEffect(() => {
    let cancelled = false;
    fetchContentIndex()
      .then((index) => !cancelled && setState({ status: "ready", index }))
      .catch(
        (err) =>
          !cancelled &&
          setState({ status: "error", message: err instanceof Error ? err.message : String(err) }),
      );
    return () => {
      cancelled = true;
    };
  }, []);

  return <ContentIndexContext.Provider value={state}>{children}</ContentIndexContext.Provider>;
}

// For tests and stories: provide an index directly
export function StaticContentIndex({ index, children }: { index: ContentIndex; children: ReactNode }) {
  return (
    <ContentIndexContext.Provider value={{ status: "ready", index }}>{children}</ContentIndexContext.Provider>
  );
}

export function useContentIndex(): ContentIndexState {
  const state = useContext(ContentIndexContext);
  if (!state) throw new Error("useContentIndex must be used inside a ContentIndexProvider");
  return state;
}
