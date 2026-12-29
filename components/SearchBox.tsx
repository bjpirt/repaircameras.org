import { SEARCH_URL } from "../lib/search/searchIndex";

type Props = {
  // The home page's, which is what the page is about
  large?: boolean;
};

// The site's search. The script (lib/search/) adds suggestions as you type
export function SearchBox({ large = false }: Props) {
  return (
    <form class={large ? "searchBox searchBox-large" : "searchBox"} action={SEARCH_URL} role="search">
      <input
        type="search"
        id="search"
        name="q"
        aria-label="Search"
        placeholder={large ? "Search for a make, model or document, e.g. Nikon F3" : "Search makes, models, documents"}
        autocomplete="off"
        autocapitalize="off"
        spellcheck="false"
      />
      <button type="submit">Search</button>
    </form>
  );
}
