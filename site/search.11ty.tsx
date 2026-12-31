import { MainTemplate } from "@components/MainTemplate";
import PageMetadata, { Page } from "../lib/types/PageMetadata";
import { SEARCH_URL } from "../lib/search/searchIndex.ts";

type ViewProps = { page: Page; collections: { all: PageMetadata[] } };

// /search/: the results are found and shown in the browser (lib/search/resultsPage.ts)
export const data = {
  permalink: SEARCH_URL,
  title: "Search",
};

export function render({ page, collections: { all: allPages } }: ViewProps): JSX.Element {
  return (
    <MainTemplate title="Search" page={page} allPages={allPages}>
      <div data-search-results>
        <h1>Search</h1>
        <noscript>
          <p>
            Searching needs JavaScript. You can still <a href="/products/">browse all the makes</a>.
          </p>
        </noscript>
      </div>
    </MainTemplate>
  );
}
