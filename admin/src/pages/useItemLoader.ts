import { useEffect, useRef } from "react";
import { useDraft } from "../drafts/DraftContext";
import { useSession } from "../session";
import { fetchItemPage, type ItemRef } from "../services/github-content";
import type { ItemEditorAction } from "./itemEditorReducer";

// Loads an existing page into the editor, from the draft so it includes
// changes saved earlier in it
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
    if (!section || !manufacturerSlug || !slug) return;
    let cancelled = false;

    fetchItemPage(token, sourceRef.current, { section, manufacturerSlug, slug })
      .then((page) => !cancelled && dispatch({ type: "LOAD_PAGE", page }))
      .catch(
        (err) =>
          !cancelled &&
          dispatch({ type: "SET_ERROR", error: err instanceof Error ? err.message : "Failed to load" }),
      );

    return () => {
      cancelled = true;
    };
  }, [token, section, manufacturerSlug, slug, dispatch]);
}
