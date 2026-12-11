import type { Document } from "./documents";
import type { DocType } from "./schemas/taxonomy";

// The Library (/library/): published documents about no product — general
// books, articles, guides and tables. Nothing marks one: it's a document whose
// Products is empty and that isn't an issue (listed by its publication) or a
// course lesson (by its course). The importer applies the same rule
// (site_records.is_library), and holds such a row back until it has its own
// title and description.

export const LIBRARY_URL = "/library/";

// A part of the National Camera repair course (importer: course_lessons.DOCTYPE)
const COURSE_LESSON = "lesson";

export type LibraryGroup = {
  docType: DocType;
  // Ids of its documents, alphabetically by title
  documents: string[];
};

export type Library = { url: string; groups: LibraryGroup[]; documents: string[] };

export function isLibraryDocument(document: Document, docTypes: DocType[]): boolean {
  const docType = docTypes.find((d) => d.slug === document.docType);
  return document.products.length === 0 && !docType?.issue && document.docType !== COURSE_LESSON;
}

// The Library's documents, grouped by doc type in the vocabulary's order. A
// doc type the vocabulary doesn't know is shown under its slug, last.
export function buildLibrary(documents: Document[], docTypes: DocType[]): Library {
  const inLibrary = documents
    .filter((d) => isLibraryDocument(d, docTypes))
    .sort((a, b) => a.entry.title.localeCompare(b.entry.title, undefined, { numeric: true }));
  const known = new Set(docTypes.map((d) => d.slug));
  const unknown = [...new Set(inLibrary.map((d) => d.docType).filter((slug) => !known.has(slug)))]
    .sort()
    .map((slug): DocType => ({ slug, display: slug || "Other", hint: "" }));
  const groups = [...docTypes, ...unknown]
    .map((docType) => ({
      docType,
      documents: inLibrary.filter((d) => d.docType === docType.slug).map((d) => d.id),
    }))
    .filter((g) => g.documents.length > 0);
  return { url: LIBRARY_URL, groups, documents: inLibrary.map((d) => d.id) };
}
