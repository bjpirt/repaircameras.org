import { MainTemplate } from "@components/MainTemplate";
import { EditPageLink } from "@components/EditPageLink";
import { FileButtons, FileCover, FileDetails, MoreForProduct } from "@components/FileDetails";
import PageMetadata, { Page } from "../lib/types/PageMetadata";
import IaFile from "../lib/types/IaFile";
import type Publication from "../lib/types/Publication";
import type { Catalog, ProductPage } from "../lib/catalog";
import { fileTrail, moreDocuments } from "../lib/filePage";
import type { Library } from "../lib/library";
import type { Taxonomy } from "../lib/schemas/taxonomy";

type ViewProps = {
  iaFile: IaFile;
  ia: Record<string, IaFile>;
  catalog: Catalog;
  taxonomy: Taxonomy;
  page: Page;
  collections: { all: PageMetadata[] };
};

type TrailData = {
  iaFile: IaFile;
  catalog: Catalog;
  publications: Record<string, Publication>;
  library: Library;
};

// A document's page: its first page large, how to read or download it, what's
// known of it, and other documents for the same product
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
    trail: ({ iaFile, catalog, publications, library }: TrailData) =>
      fileTrail(iaFile, catalog, publications, library),
  },
};

export function iaFiles({
  iaFile,
  ia,
  catalog,
  taxonomy,
  page,
  collections: { all: allPages },
}: ViewProps): JSX.Element {
  // The products whose pages list it: those it covers, and those it's related to
  const listing = (list: "documents" | "related"): ProductPage[] =>
    (catalog.listedBy[iaFile.id]?.[list] ?? []).map((id) => catalog.products[id]);
  const docTypes = Object.fromEntries(taxonomy["doc-types"].map((d) => [d.slug, d.display]));
  const more = moreDocuments(iaFile, catalog, ia);

  return (
    <MainTemplate
      title={iaFile.title}
      page={page}
      allPages={allPages}
      pageScripts={<script src="/static/js/ia-embed.js" defer></script>}
    >
      <div class="filePage">
        <FileCover file={iaFile} />
        <div class="fileAbout">
          <div class="page-title-row">
            <h1>{iaFile.title}</h1>
            <EditPageLink page={page} />
          </div>
          {iaFile.description ? <p>{iaFile.description}</p> : undefined}
          <FileButtons file={iaFile} />
          <FileDetails
            file={iaFile}
            kind={docTypes[iaFile.docType ?? ""]}
            covers={listing("documents")}
            related={listing("related")}
          />
        </div>
      </div>
      {more ? <MoreForProduct more={more} docTypes={docTypes} /> : undefined}
    </MainTemplate>
  );
}

export const render = iaFiles;
