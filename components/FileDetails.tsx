import type { ProductPage } from "../lib/catalog";
import type { MoreDocuments } from "../lib/filePage";
import { formatFileSize } from "../lib/formatSize";
import { thumbnailUrl } from "../lib/thumbnails";
import type IaFile from "../lib/types/IaFile";

// The links that open the reader do so on the page (static/js/ia-embed.js), and
// without scripts lead to the document on the Internet Archive
const readLink = (file: IaFile, className: string, children: JSX.Children) => (
  <a class={className} href={file.detailsUrl} data-ia-embed={file.embedUrl} data-ia-title={file.title}>
    {children}
  </a>
);

// The document's first page, which opens the reader in its place
export function FileCover({ file }: { file: IaFile }) {
  return (
    <div class="fileCover">
      {readLink(
        file,
        "fileCover-link",
        <>
          <img src={file.cover ?? thumbnailUrl(file.thumbnail)} alt={`First page of ${file.title}`} />
          <span class="fileCover-cta">Read online</span>
        </>,
      )}
    </div>
  );
}

export function FileButtons({ file }: { file: IaFile }) {
  return (
    <p class="fileButtons">
      <a class="fileDownload" href={file.downloadUrl}>
        Download PDF{file.size ? ` · ${formatFileSize(file.size)}` : ""}
      </a>
      {readLink(file, "fileRead", "Read online")}
    </p>
  );
}

const productLinks = (products: ProductPage[]) => (
  <ul>
    {products.map(({ title, url }) => (
      <li>
        <a href={url}>{title}</a>
      </li>
    ))}
  </ul>
);

type DetailsProps = {
  file: IaFile;
  // Its doc type's label
  kind?: string;
  covers: ProductPage[];
  related: ProductPage[];
};

// What's known of the document. A row for anything unknown is left out
export function FileDetails({ file, kind, covers, related }: DetailsProps) {
  const rows: [string, JSX.Children | undefined][] = [
    ["Document type", kind],
    ["Author", file.author],
    ["Pages", file.pages ? String(file.pages) : undefined],
    ["File size", file.size ? `${formatFileSize(file.size)} PDF` : undefined],
    ["Covers", covers.length > 0 ? productLinks(covers) : undefined],
    ["Also useful for", related.length > 0 ? productLinks(related) : undefined],
    ["Hosted by", <a href={file.detailsUrl}>Internet Archive</a>],
  ];
  return (
    <table class="fileDetails">
      <tbody>
        {rows
          .filter(([, value]) => value)
          .map(([label, value]) => (
            <tr>
              <th scope="row">{label}</th>
              <td>{value}</td>
            </tr>
          ))}
      </tbody>
    </table>
  );
}

type MoreProps = { more: MoreDocuments; docTypes: Record<string, string> };

// Other documents for the product it's about
export function MoreForProduct({ more: { page, files }, docTypes }: MoreProps) {
  return (
    <section class="moreDocuments">
      <div class="makeHeading">
        <h2>More for the {page.title}</h2>
        <a class="makeAll" href={page.url}>
          All {String(page.documents.length)} documents
        </a>
      </div>
      <ul>
        {files.map((file) => (
          <li>
            <a href={file.url}>
              <img src={thumbnailUrl(file.thumbnail)} alt="" loading="lazy" />
              <span>{file.title}</span>
            </a>
            <span class="searchDetail">{docTypes[file.docType ?? ""] ?? ""}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}
