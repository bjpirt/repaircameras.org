import { MainTemplate } from "@components/MainTemplate";
import { EditPageLink } from "@components/EditPageLink";
import PageMetadata, { Page } from "../lib/types/PageMetadata";
import IaFile from "../lib/types/IaFile";
import { formatFileSize } from "../lib/formatSize";
import { thumbnailUrl } from "../lib/thumbnails";
import type { Catalog, ProductPage } from "../lib/catalog";
import type { Library } from "../lib/library";

type ViewProps = {
  iaFile: IaFile;
  catalog: Catalog;
  page: Page;
  collections: { all: PageMetadata[] };
};

export const data = {
  pagination: {
    data: "ia",
    size: 1,
    alias: "iaFile",
    // Every file page in collections.all, for breadcrumbs and the sitemap
    addAllPagesToCollections: true,
    resolve: "values",
  },
  eleventyComputed: {
    permalink: ({ iaFile }: { iaFile: IaFile }) => iaFile.url,
    title: ({ iaFile }: { iaFile: IaFile }) => iaFile.title,
    // A Library document's trail goes through the Library: Home › Library › it
    trail: ({ iaFile, library }: { iaFile: IaFile; library: Library }) =>
      library.documents.includes(iaFile.id) ? [{ title: "Library", url: library.url }] : undefined,
  },
};

// The products whose pages list this file, so a manual page links back into the
// site: those it covers, or those it's related to
const usedBy = (iaFile: IaFile, catalog: Catalog, list: "documents" | "related"): ProductPage[] =>
  Object.values(catalog.products)
    .filter((p) => p[list].includes(iaFile.id))
    .sort((a, b) => a.title.localeCompare(b.title, undefined, { numeric: true }));

const productList = (heading: string, products: ProductPage[]) => (
  <div class="iaUsedBy">
    <h3>{heading}</h3>
    <ul>
      {products.map((product) => (
        <li>
          <a href={product.url}>{product.title}</a>
        </li>
      ))}
    </ul>
  </div>
);

const readerFacade = (iaFile: IaFile) => {
  return (
    <div class="iaReader">
      <button
        type="button"
        class="iaReader-facade"
        data-ia-embed={iaFile.embedUrl}
        data-ia-title={iaFile.title}
      >
        <img src={thumbnailUrl(iaFile.thumbnail)} alt={`Cover of ${iaFile.title}`} />
        <span class="iaReader-cta">Read online</span>
      </button>
      <noscript>
        <p>
          <a href={iaFile.detailsUrl} target="_blank" rel="noopener">
            Read this file on the Internet Archive
          </a>
        </p>
      </noscript>
    </div>
  );
};

export function iaFiles({
  iaFile,
  catalog,
  page,
  collections: { all: allPages },
}: ViewProps): JSX.Element {
  const products = usedBy(iaFile, catalog, "documents");
  const related = usedBy(iaFile, catalog, "related");

  return (
    <MainTemplate
      title={iaFile.title}
      page={page}
      allPages={allPages}
      pageScripts={<script src="/static/js/ia-embed.js" defer></script>}
    >
      <div id="content">
        <div class="page-title-row">
          <h2>{iaFile.title}</h2>
          <EditPageLink page={page} />
        </div>
        {iaFile.author ? <p class="iaAuthor">Author: {iaFile.author}</p> : undefined}
        {iaFile.description ? <p>{iaFile.description}</p> : undefined}

        {readerFacade(iaFile)}

        <p class="iaActions">
          <a class="iaDownload" href={iaFile.downloadUrl}>
            Download PDF
            {iaFile.size ? ` (${formatFileSize(iaFile.size)})` : ""}
          </a>
        </p>

        <p class="iaAttribution">
          This file is hosted by the{" "}
          <a href={iaFile.detailsUrl} target="_blank" rel="noopener">
            Internet Archive
          </a>
          .
        </p>

        {products.length > 0 ? productList("What this file covers", products) : undefined}
        {related.length > 0 ? productList("Also useful for", related) : undefined}
      </div>
    </MainTemplate>
  );
}

export const render = iaFiles;
