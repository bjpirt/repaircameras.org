import { MainTemplate } from "@components/MainTemplate";
import { ResourceLink } from "@components/ResourceLink";
import PageMetadata, { Page } from "../lib/types/PageMetadata";
import IaFile from "../lib/types/IaFile";
import { LIBRARY_URL, type Library } from "../lib/library.ts";

type ViewProps = {
  library: Library;
  ia: Record<string, IaFile>;
  page: Page;
  collections: { all: PageMetadata[] };
};

// /library/: books, articles, guides and tables about no one product, grouped
// by what kind of document they are
export const data = {
  permalink: LIBRARY_URL,
  title: "Library",
};

export function render({ library, ia, page, collections: { all: allPages } }: ViewProps): JSX.Element {
  return (
    <MainTemplate title="Library" page={page} allPages={allPages}>
      <div id="content">
        <h2>Library</h2>
        <p>
          Books, articles and notes on how cameras work and how to look after them, not tied to
          any one camera.
        </p>
      </div>

      {library.groups.length === 0 ? (
        <p>Nothing is in the library yet. Check back soon!</p>
      ) : (
        library.groups.map((group) => (
          <div class="files">
            <h3>{group.docType.display}</h3>
            <div class="fileList">
              {group.documents
                .map((id) => ia[id])
                .filter(Boolean)
                .map((file) => (
                  <ResourceLink
                    url={file.url}
                    file={file}
                    badge="Internet Archive"
                    size={file.size}
                    newTab={false}
                  />
                ))}
            </div>
          </div>
        ))
      )}
    </MainTemplate>
  );
}
