import { MainTemplate } from "@components/MainTemplate";
import { SearchBox } from "@components/SearchBox";
import { NOT_FOUND_URL } from "../lib/notFound.ts";
import type { Page } from "../lib/types/PageMetadata";

// Shown at any address with nothing at it. Left out of collections, so the
// sitemap doesn't list it
export const data = {
  permalink: NOT_FOUND_URL,
  title: "Page not found",
  eleventyExcludeFromCollections: true,
};

export function render({ page }: { page: Page }): JSX.Element {
  return (
    <MainTemplate title="Page not found" page={page} allPages={[]}>
      <div class="notFound">
        <h1>Page not found</h1>
        <p>There's nothing at this address. The page may have moved, or the link may be wrong.</p>
        <SearchBox large />
        <p>
          Or browse the <a href="/products/">makes</a>, <a href="/publications/">publications</a> and{" "}
          <a href="/library/">Library</a>.
        </p>
      </div>
    </MainTemplate>
  );
}
