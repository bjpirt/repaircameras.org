import IaFile from "./types/IaFile";

// Made once, as localeCompare() with options is slow
const titles = new Intl.Collator("en", { numeric: true, sensitivity: "base" }).compare;

// A page's files, alphabetically by title (numbers in natural order, so
// "Part 2" sorts before "Part 10"). Throws on an id with no matching file, so a
// typo in frontmatter fails the build.
export const relatedFilesFor = (relatedArchives: string[], ia: Record<string, IaFile>): IaFile[] =>
  relatedArchives
    .map((id) => {
      if (!ia[id]) throw new Error(`Archived file not found: ${id}`);
      return ia[id];
    })
    .sort((a, b) => titles(a.title, b.title));
