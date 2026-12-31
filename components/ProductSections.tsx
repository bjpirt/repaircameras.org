import { makeTypeUrl, type ProductPage } from "../lib/catalog";
import type { ProductDocuments } from "../lib/productPage";
import type IaFile from "../lib/types/IaFile";
import { ResourceLink } from "./ResourceLink";

type DocumentsProps = {
  heading: string;
  // What the group is, under its heading
  about?: string;
  files: IaFile[];
  // Labels by slug
  docTypes: Record<string, string>;
};

// A group of a product's documents, or nothing when there are none
export function DocumentGroup({ heading, about, files, docTypes }: DocumentsProps) {
  if (files.length === 0) return undefined;
  return (
    <section class="productDocuments">
      <h2>
        {heading} <span class="searchCount">{String(files.length)}</span>
      </h2>
      {about ? <p class="browseIntro">{about}</p> : undefined}
      <div class="fileList">
        {files.map((file) => (
          <ResourceLink
            url={file.url}
            file={file}
            kind={docTypes[file.docType ?? ""]}
            pages={file.pages}
            size={file.size}
            newTab={false}
          />
        ))}
      </div>
    </section>
  );
}

type GroupsProps = {
  make: string;
  documents: ProductDocuments;
  related: IaFile[];
  docTypes: Record<string, string>;
};

export function ProductDocumentGroups({ make, documents, related, docTypes }: GroupsProps) {
  return (
    <>
      <DocumentGroup
        heading={`From ${make}`}
        about="The maker's own manuals, parts lists and diagrams"
        files={documents.fromMake}
        docTypes={docTypes}
      />
      <DocumentGroup
        heading="Independent"
        about="Notes, guides and articles by repairers, suppliers and trade journals"
        files={documents.independent}
        docTypes={docTypes}
      />
      <DocumentGroup
        heading="Related documents"
        about="About something else, but useful with this"
        files={related}
        docTypes={docTypes}
      />
    </>
  );
}

type AsideProps = { page: ProductPage; similar: ProductPage[]; goesWith: ProductPage[] };

// Beside the documents: what it goes with and similar products of its make
export function ProductAside({ page: { make, type }, similar, goesWith }: AsideProps) {
  if (similar.length === 0 && goesWith.length === 0) return undefined;
  const typeName = `${make.name} ${type.label.toLowerCase()}`;
  return (
    <aside class="productAside">
      {goesWith.length > 0 ? (
        <section>
          <h2>Goes with</h2>
          <ul>
            {goesWith.map(({ title, url }) => (
              <li>
                <a href={url}>{title}</a>
              </li>
            ))}
          </ul>
        </section>
      ) : undefined}
      {similar.length > 0 ? (
        <section>
          <h2>Similar {typeName}</h2>
          <ul>
            {similar.map(({ title, url, documents }) => (
              <li>
                <a href={url}>{title}</a>
                <span class="searchCount" title={`${documents.length} ${documents.length === 1 ? "document" : "documents"}`}>
                  {String(documents.length)}
                </span>
              </li>
            ))}
          </ul>
          <a class="productAsideAll" href={makeTypeUrl(type.slug, make.id)}>
            All {typeName}
          </a>
        </section>
      ) : undefined}
    </aside>
  );
}
