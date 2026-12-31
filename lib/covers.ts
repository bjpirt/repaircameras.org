// A document's cover: its first page, which the importer's covers stage draws
// (importer/pipeline/covers.py). Served as it is for the document's own page,
// and shrunk for its thumbnail everywhere else
export const COVERS_DIR = "site/_data/covers";
export const COVERS_URL = "/img/covers/";

export const coverUrl = (id: string): string => `${COVERS_URL}${id}.jpg`;
