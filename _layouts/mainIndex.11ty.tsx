import { MainTemplate } from "@components/MainTemplate";
import PageMetadata, { Page } from "../lib/types/PageMetadata";
import Link from "../lib/types/Link";
import IaFile from "../lib/types/IaFile";
import Publication from "../lib/types/Publication";
import { SearchBox } from "@components/SearchBox";
import { PublicationLink } from "@components/PublicationLink";
import type { Catalog } from "../lib/catalog";
import type { Library } from "../lib/library";

type ViewProps = {
  collections: {
    all: PageMetadata[];
  };
  catalog: Catalog;
  page: Page;
  links: Record<string, Link>;
  ia: Record<string, IaFile>;
  publications: Record<string, Publication>;
  library: Library;
};

export function index({
  collections,
  catalog,
  page,
  links,
  ia,
  publications,
  library,
}: ViewProps): JSX.Element {
  const productCount = Object.keys(catalog.products).length;
  const makeCount = catalog.makes.filter((m) => m.types.length > 0).length;
  const resourceCount =
    Object.keys(links).length +
    Object.keys(ia).length;
  const preMain =
    page.url === "/" ? (
      <div id="banner">
        <h2>Helping to keep cameras alive</h2>
        <h2 class="sub">
          An open archive of {resourceCount} resources covering{" "}
          {productCount} cameras, lenses and more from {makeCount} manufacturers
        </h2>
        <SearchBox large />
      </div>
    ) : undefined;

  return (
    <MainTemplate
      title={""}
      page={page}
      allPages={collections.all}
      preMain={preMain}
    >
      {catalog.types.map((typePage) => (
        <>
          <h3>
            <a href={typePage.url}>{typePage.title}</a>
          </h3>
          <ul class="linkList">
            {typePage.makes.map((m) => (
              <li>
                <a href={m.url}>{m.make.name}</a>
              </li>
            ))}
          </ul>
        </>
      ))}

      {Object.keys(publications).length > 0 ? (
        <div class="files publications">
          <h3>
            <a href="/publications/">Publications</a>
          </h3>
          <div class="fileList">
            {Object.values(publications).map((publication) => (
              <PublicationLink publication={publication} ia={ia} />
            ))}
          </div>
        </div>
      ) : undefined}

      {library.documents.length > 0 ? (
        <div class="files library">
          <h3>
            <a href={library.url}>Library</a>
          </h3>
          <p>
            Books, articles and notes on how cameras work and how to look after them, not tied to
            any one camera.
          </p>
        </div>
      ) : undefined}
    </MainTemplate>
  );
}

export const render = index;
