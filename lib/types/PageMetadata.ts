export type Page = {
  url: string;
};

type PageMetadata = {
  page: Page;
  url: string;
  data: {
    manufacturer?: string;
    // YAML parses purely numeric models (e.g. `model: 139`) as numbers
    model?: string | number;
    title?: string;
    relatedArchives?: string[] | null;
    relatedLinks?: string[] | null;
    aliases?: string[];
  };
};

export default PageMetadata;
