import { formatFileSize } from "./formatSize";

type Info = { kind?: string; author?: string; pages?: number; size?: number };

// A thumbnail card's one line about a document: what kind it is, who wrote it and what the
// file is, e.g. "Service Notes | Rick Oleson | 12 page PDF 4.2 MB". Parts that aren't known are left
// out; a card with none of them (a link, a publication) has no line.
export function resourceInfo({ kind, author, pages, size }: Info): string | undefined {
  const file = [
    pages ? `${pages} page` : undefined,
    pages || size ? "PDF" : undefined,
    size ? formatFileSize(size) : undefined,
  ].filter(Boolean).join(" ");
  const parts = [kind, author, file].filter(Boolean);
  return parts.length > 0 ? parts.join(" | ") : undefined;
}
