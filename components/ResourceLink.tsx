import Resource from "../lib/types/Resource";
import { formatFileSize } from "../lib/formatSize";
import { thumbnailUrl } from "../lib/thumbnails";

type Props = {
  url: string;
  file: Resource;
  badge?: string;
  size?: number;
  // PDFs and external resources open in a new tab; on-site pages don't
  newTab?: boolean;
};

export function ResourceLink({
  url,
  file,
  badge,
  size,
  newTab = true,
}: Props) {
  const meta = [badge, size ? `PDF ${formatFileSize(size)}` : undefined].filter(
    Boolean
  );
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
        <a href={url} target={target}>
          {file.title}
        </a>
        {file.author ? <p class="resourceAuthor">Author: {file.author}</p> : undefined}
        {/* Cut short to fit the card; hover shows it all, as does the file's page */}
        {file.description ? (
          <p class="description" title={file.description}>
            {file.description}
          </p>
        ) : undefined}
        {meta.length > 0 ? <p class="resourceMeta">{meta.join(" · ")}</p> : undefined}
      </div>
    </div>
  );
}
