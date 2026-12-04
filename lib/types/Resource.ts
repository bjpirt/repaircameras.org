import { ImageCollection } from "./ImageMetadata";

// Anything shown as a thumbnail card: a file, link or publication
type Resource = {
  title: string;
  description?: string;
  thumbnail: ImageCollection;
};

export default Resource;
