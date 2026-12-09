// Pages that have moved: site/_data/redirects.json lists each old URL with its
// new one, and site/redirects.11ty.js writes a page at the old URL that sends
// browsers and search engines on to the new one.

export type Redirect = { from: string; to: string };

const escapeAttribute = (value: string): string =>
  value.replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/</g, "&lt;");

// The redirects in a stable order, checking each is a site path
export const redirectList = (redirects: Redirect[]): Redirect[] =>
  redirects
    .map(({ from, to }) => {
      for (const url of [from, to]) {
        if (typeof url !== "string" || !url.startsWith("/") || !url.endsWith("/")) {
          throw new Error(`Redirect ${from} → ${to}: ${url} must be a site path like /cameras/nikon/f2/`);
        }
      }
      return { from, to };
    })
    .sort((a, b) => a.from.localeCompare(b.from));

// A page that refreshes straight to the new address, and names it canonical
export const redirectPage = (to: string, siteUrl: string): string => {
  const href = escapeAttribute(to);
  return `<!DOCTYPE html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <title>Moved</title>
    <link rel="canonical" href="${escapeAttribute(siteUrl)}${href}" />
    <meta name="robots" content="noindex" />
    <meta http-equiv="refresh" content="0; url=${href}" />
  </head>
  <body>
    <p>This page has moved to <a href="${href}">${href}</a>.</p>
  </body>
</html>
`;
};
