import type { IaEntry } from "./schemas/iaEntry";
import { PUBLISHED_STATES, type LibraryRow } from "./schemas/libraryRow";

const IA_ID_PREFIX = "repaircameras-";

// A published document as the site uses it: the entry its file page and links
// are built from, the products it covers (the headline first), those it's
// related to (useful for, without covering them), and its doc type
export type Document = {
  id: string;
  entry: IaEntry;
  products: string[];
  related: string[];
  docType: string;
};

// Its id, used in /files/{id}/: the item's identifier without our prefix (an
// adopted item with another prefix keeps its identifier as-is)
export const documentId = (identifier: string): string =>
  identifier.startsWith(IA_ID_PREFIX) ? identifier.slice(IA_ID_PREFIX.length) : identifier;

export const parseProducts = (value: string): string[] =>
  value.split(",").map((id) => id.trim()).filter(Boolean);

// The published rows, each read as stored: nothing here is worked out, only
// taken from the column that holds it
export function publishedDocuments(rows: LibraryRow[]): Document[] {
  return rows
    .filter((row) => PUBLISHED_STATES.includes(row.State) && row.ArchiveId.trim())
    .map((row) => {
      const entry: IaEntry = {
        identifier: row.ArchiveId,
        file: row.OutputPath.split("/").pop() ?? "",
        title: row.Title,
        ...(row.Description && { description: row.Description }),
        ...(row.Author && { author: row.Author }),
        ...(Number(row.Pages) > 0 && { pages: Number(row.Pages) }),
        ...(row.ArchiveSize && { size: Number(row.ArchiveSize) }),
        ...(row.IssueMonth && { publication: row.Series, date: row.IssueMonth }),
        ...(row.IssueMonth && row.IssueLabel && { issue: row.IssueLabel }),
      };
      return {
        id: documentId(row.ArchiveId),
        entry,
        products: parseProducts(row.Products),
        related: parseProducts(row.RelatedProducts),
        docType: row.DocType,
      };
    })
    .sort((a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0));
}
