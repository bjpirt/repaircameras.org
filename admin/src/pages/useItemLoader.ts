import { useEffect, useRef } from "react";
import { useDraft } from "../drafts/DraftContext";
import { useSession } from "../session";
import { fetchItemPage, listPdfFiles, type ItemRef } from "../services/github-content";
import type { ItemEditorAction } from "./itemEditorReducer";

// Loads an existing page into the editor (from the draft, so it includes
// changes saved earlier in it), plus the legacy local PDFs to pick from
export function useItemLoader(item: ItemRef | null, dispatch: React.Dispatch<ItemEditorAction>) {
  const { token } = useSession();
  const { source } = useDraft();

  // Read from wherever the draft was when the editor opened. Saving the first
  // change starts a draft, which shouldn't reload the page being edited.
  const sourceRef = useRef(source);

  const section = item?.section;
  const manufacturerSlug = item?.manufacturerSlug;
  const slug = item?.slug;

  useEffect(() => {
    let cancelled = false;

    async function load() {
      try {
        if (section && manufacturerSlug && slug) {
          const page = await fetchItemPage(token, sourceRef.current, { section, manufacturerSlug, slug });
          if (!cancelled) dispatch({ type: "LOAD_PAGE", page });
        }
      } catch (err) {
        if (!cancelled) {
          dispatch({ type: "SET_ERROR", error: err instanceof Error ? err.message : "Failed to load" });
        }
      }
    }

    load();
    listPdfFiles(token)
      .then((pdfs) => !cancelled && dispatch({ type: "SET_AVAILABLE_PDFS", pdfs }))
      .catch(() => {
        // Only the legacy PDF picker needs these
      });

    return () => {
      cancelled = true;
    };
  }, [token, section, manufacturerSlug, slug, dispatch]);
}
