import { MainTemplate } from "@components/MainTemplate";
import PageMetadata, { Page } from "../lib/types/PageMetadata";
import IaFile from "../lib/types/IaFile";
import Publication from "../lib/types/Publication";
import { HomeSections } from "@components/HomeSections";
import { SearchBox } from "@components/SearchBox";
import type { Browse } from "../lib/browse";
import type { Catalog } from "../lib/catalog";
import { buildHomePage, LIBRARY_COVER, PUBLICATIONS_COVER } from "../lib/homePage";
import type { Library } from "../lib/library";
import { issuesForPublication } from "../lib/publications";
import { thumbnailUrl } from "../lib/thumbnails";

type ViewProps = {
  collections: {
    all: PageMetadata[];
  };
  catalog: Catalog & { browse: Browse };
  page: Page;
  ia: Record<string, IaFile>;
  publications: Record<string, Publication>;
  library: Library;
};

export function index({ collections, catalog, page, ia, publications, library }: ViewProps): JSX.Element {
  const home = buildHomePage(catalog, catalog.browse, Object.keys(ia).length);
  const banner = (
    <div id="banner">
      <h1>Helping to keep cameras alive</h1>
      <p>
        An open archive of {home.documents.toLocaleString("en")} repair documents for{" "}
        {home.products.toLocaleString("en")} cameras, lenses and more from {String(home.allMakes.count)} makers
      </p>
      <SearchBox large />
    </div>
  );

  return (
    <MainTemplate title={""} page={page} allPages={collections.all} preMain={banner}>
      <HomeSections
        home={home}
        publications={Object.values(publications)
          .filter((p) => issuesForPublication(ia, p.id).length > 0)
          .map((p) => p.title)}
        publicationsCover={ia[PUBLICATIONS_COVER] && thumbnailUrl(ia[PUBLICATIONS_COVER].thumbnail)}
        libraryCover={ia[LIBRARY_COVER] && thumbnailUrl(ia[LIBRARY_COVER].thumbnail)}
        libraryUrl={library.documents.length > 0 ? library.url : undefined}
      />
    </MainTemplate>
  );
}

export const render = index;
