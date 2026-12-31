import { el } from "./dom";
import { showResults } from "./resultsPage";
import { createSearcher, type Searcher } from "./search";
import { SEARCH_INDEX_URL, type SearchIndex } from "./searchIndex";
import { addSuggestions } from "./suggestions";

// The search script every page loads, bundled by site/searchScript.11ty.js

type Loaded = { index: SearchIndex; searcher: Searcher };

let loading: Promise<Loaded> | undefined;
const load = (): Promise<Loaded> => {
  loading ??= fetch(SEARCH_INDEX_URL)
    .then((response) => {
      if (!response.ok) throw new Error(`${SEARCH_INDEX_URL}: ${response.status}`);
      return response.json() as Promise<SearchIndex>;
    })
    .then((index) => ({ index, searcher: createSearcher(index) }))
    .catch((error) => {
      // So the next search tries again
      loading = undefined;
      throw error;
    });
  return loading;
};

export function start(): void {
  const form = document.querySelector<HTMLFormElement>("form.searchBox");
  if (form) addSuggestions(form, load);

  const results = document.querySelector<HTMLElement>("[data-search-results]");
  if (!results) return;
  const query = new URLSearchParams(window.location.search).get("q");
  const input = form?.querySelector<HTMLInputElement>("input[name=q]");
  if (input && query) input.value = query;
  load().then(
    ({ index, searcher }) => showResults(results, index, searcher),
    () =>
      results.replaceChildren(
        el("h1", {}, "Search"),
        el(
          "p",
          {},
          "The search couldn't be loaded. Reload the page to try again, or ",
          el("a", { href: "/products/" }, "browse all the makes"),
          ".",
        ),
      ),
  );
}
