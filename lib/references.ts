// Checks that pages only point at files and links that exist, and finds files
// nothing points at

export type PageReferences = {
  path: string;
  relatedArchives: string[];
  relatedLinks: string[];
};

export type ReferenceReport = {
  // A page points at a file or link that doesn't exist; fails the check
  broken: string[];
  // A file no page lists and no publication includes; reported, not fatal,
  // since its own page on the site still works
  unused: string[];
};

export function checkReferences(
  pages: PageReferences[],
  files: { id: string; publication?: string }[],
  linkIds: string[],
): ReferenceReport {
  const fileIds = new Set(files.map((file) => file.id));
  const knownLinks = new Set(linkIds);

  const broken = pages.flatMap((page) => [
    ...page.relatedArchives
      .filter((id) => !fileIds.has(id))
      .map((id) => `${page.path} lists file "${id}", which isn't in site/_data/ia`),
    ...page.relatedLinks
      .filter((id) => !knownLinks.has(id))
      .map((id) => `${page.path} lists link "${id}", which isn't in site/_data/links`),
  ]);

  const listed = new Set(pages.flatMap((page) => page.relatedArchives));
  const unused = files
    .filter((file) => !listed.has(file.id) && !file.publication)
    .map((file) => `site/_data/ia/${file.id}.json isn't listed on any page`);

  return { broken, unused };
}
