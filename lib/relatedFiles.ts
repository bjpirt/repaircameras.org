import File from "./types/File";
import IaFile from "./types/IaFile";

// One entry in a page's Files section, whether the PDF is hosted locally or on
// the Internet Archive
export type RelatedFile = {
  id: string;
  url: string;
  file: File;
  badge?: string;
  size?: number;
  newTab: boolean;
};

// Local PDFs and Internet Archive files merged into one list, alphabetically by
// title (numbers in natural order, so "Part 2" sorts before "Part 10"). Throws
// on an id with no matching file, so a typo in frontmatter fails the build.
export const relatedFilesFor = (
  relatedFiles: string[],
  files: Record<string, File>,
  relatedArchives: string[],
  ia: Record<string, IaFile>,
): RelatedFile[] => {
  const local = relatedFiles.map((id): RelatedFile => {
    if (!files[id]) throw new Error(`File not found: ${id}`);
    return { id, url: `/files/${id}.pdf`, file: files[id], newTab: true };
  });

  const archived = relatedArchives.map((id): RelatedFile => {
    if (!ia[id]) throw new Error(`Archived file not found: ${id}`);
    return {
      id,
      url: ia[id].url,
      file: ia[id],
      badge: "Internet Archive",
      size: ia[id].size,
      newTab: false,
    };
  });

  const title = (entry: RelatedFile) => entry.file.title ?? entry.id;

  return [...local, ...archived].sort((a, b) =>
    title(a).localeCompare(title(b), undefined, {
      numeric: true,
      sensitivity: "base",
    }),
  );
};
