import Resource from "../lib/types/Resource";
import { resourceInfo } from "../lib/resourceInfo";
import { thumbnailUrl } from "../lib/thumbnails";

type Props = {
  url: string;
  file: Resource;
  // What kind of document it is, e.g. "Parts List"
  kind?: string;
  pages?: number;
  size?: number;
  // PDFs and external resources open in a new tab; on-site pages don't
  newTab?: boolean;
};

export function ResourceLink({
  url,
  file,
  kind,
  pages,
  size,
  newTab = true,
}: Props) {
  const info = resourceInfo({ kind, author: file.author, pages, size });
  const target = newTab ? "_blank" : undefined;

  return (
    <div class="fileLink">
      <div class="thumbnail">
        <a href={url} target={target}>
          <img
            src={thumbnailUrl(file.thumbnail)}
            alt="Document thumbnail"
          />
        </a>
      </div>
      <div class="details">
        {/* The title and description are cut short to fit the card; hover shows
            them in full, as does the file's page */}
        <a class="resourceTitle" href={url} target={target} title={file.title}>
          {file.title}
        </a>
        {info ? <p class="resourceInfo">{info}</p> : undefined}
        {file.description ? (
          <p class="description" title={file.description}>
            {file.description}
          </p>
        ) : undefined}
      </div>
    </div>
  );
}
