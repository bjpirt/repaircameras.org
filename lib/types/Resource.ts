import { ImageCollection } from "./ImageMetadata";

// Anything shown as a thumbnail card: a file, link or publication
type Resource = {
  title: string;
  description?: string;
  // Who wrote it: set for a document, not a link or publication
  author?: string;
  thumbnail: ImageCollection;
};

export default Resource;
