import { ImageCollection } from "./ImageMetadata";

// A file hosted on the Internet Archive rather than in this repo. The metadata
// is snapshotted from the IA record at import time so builds stay offline.
type IaFile = {
  id: string;
  identifier: string;
  file: string;
  title: string;
  description?: string;
  // Who wrote it (the library's Author)
  author?: string;
  // How many pages the PDF has (the library's Pages)
  pages?: number;
  size?: number;
  // Set when the file is an issue of a publication (see lib/publications.ts)
  publication?: string;
  // ISO-ish issue date, "YYYY-MM", used to group issues by year
  date?: string;
  // Label for the issue within its year, e.g. "May-June"
  issue?: string;
  // The product ids it's listed under, headline first (the library's Products)
  products?: string[];
  // The products it's useful for without covering them (the library's RelatedProducts)
  related?: string[];
  // What kind of document it is, a slug from taxonomy/doc-types.json
  docType?: string;
  url: string;
  detailsUrl: string;
  downloadUrl: string;
  embedUrl: string;
  thumbnail: ImageCollection;
  // Where its cover is, a 600px picture of its first page, once it has one
  cover?: string;
};

export default IaFile;
