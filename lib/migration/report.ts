import type { MigrationResult } from "./migrate";

// The migration's reports as markdown, for review before cutover. Every list is
// written out in full; migration-report.json has the same data.

const table = (headings: string[], rows: (string | number)[][]): string =>
  rows.length === 0
    ? "_None._\n"
    : [
        `| ${headings.join(" | ")} |`,
        `| ${headings.map(() => "---").join(" | ")} |`,
        ...rows.map((row) => `| ${row.map((cell) => String(cell).replace(/\|/g, "\\|")).join(" | ")} |`),
      ].join("\n") + "\n";

const list = (items: string[]): string => (items.length === 0 ? "_None._\n" : items.map((i) => `- ${i}\n`).join(""));

export function renderReport({ makes, products, series, redirects, documentProducts, report }: MigrationResult): string {
  const types = new Map<string, number>();
  for (const { record } of Object.values(products)) types.set(record.productType, (types.get(record.productType) ?? 0) + 1);

  return [
    "# Product migration report\n",
    "## Summary\n",
    table(
      ["What", "Count"],
      [
        ["Make records", Object.keys(makes).length],
        ["Product records", Object.keys(products).length],
        ...[...types].sort().map(([type, n]): [string, number] => [`— ${type}`, n]),
        ["Series records", Object.keys(series).length],
        ["Documents with Products", Object.keys(documentProducts).length],
        ["Redirects", redirects.length],
      ],
    ),
    "## Product types\n",
    "### Defaulted from the old section (no document names the product)\n",
    table(["Product", "Type"], report.typeDefaulted.map((t) => [t.product, t.productType])),
    "### Documents disagree (the most common type wins; reviewed rows outvote guessed ones)\n",
    table(
      ["Product", "Chosen", "Votes"],
      report.typeConflicts.map((t) => [
        t.product,
        t.productType,
        Object.entries(t.votes).map(([type, n]) => `${type} ${n}`).join(", "),
      ]),
    ),
    "### Pages setting a product type that doesn't exist (ignored)\n",
    table(["Product", "Page says"], report.typeUnknown.map((t) => [t.product, t.productType])),
    "## Names\n",
    "### A name that matches more than one product (the first is used)\n",
    table(["Make", "Name", "Products"], report.ambiguousNames.map((a) => [a.make, a.name, a.products.join(", ")])),
    "### Pages naming their make differently from its record (the page's spelling is dropped)\n",
    table(["Product", "Page says", "Make record"], report.pageMakeNames.map((p) => [p.product, p.pageManufacturer, p.makeName])),
    "### Frontmatter the product records don't keep\n",
    table(["Product", "Fields"], report.droppedFrontmatter.map((d) => [d.product, d.fields.join(", ")])),
    "### Makes in makes.json with no pages (no record is made, so guessing loses them)\n",
    table(["Make", "Aliases"], report.makesWithoutPages.map((m) => [m.name, m.aliases.join(", ")])),
    "### Products made from the library (a published document's headline with no page)\n",
    table(["Product", "Model", "Document"], report.libraryProducts.map((p) => [p.product, p.model, p.fileId])),
    "### ...whose slug another product has (none made; the document's headline stays unresolved)\n",
    table(["Document", "Model", "Slug taken by"], report.libraryProductClashes.map((c) => [c.fileId, c.model, c.product])),
    "## Documents\n",
    "### Published documents whose pages and library disagree on products\n",
    "Products becomes the union of both. _Pages only_: a page lists it but the library doesn't name it. _Library only_: the library names it but no page lists it, so it gains a page.\n\n",
    table(
      ["Document", "Pages only", "Library only"],
      report.productsMismatch.map((m) => [`${m.title} (\`${m.identifier}\`)`, m.pagesOnly.join(", "), m.libraryOnly.join(", ")]),
    ),
    "### Published documents with no products (they'd appear on no product page)\n",
    `${report.issuesWithoutProducts} whole issues of a series have none, which is fine: their series' page lists them. The rest:\n\n`,
    table(["Document", "Identifier"], report.publishedWithoutProducts.map((d) => [d.title, d.identifier])),
    "### Make + Model that match no product (rows not set aside)\n",
    table(
      ["Manufacturer", "Model", "Rows", "Published"],
      report.unresolvedHeadlines.map((u) => [u.manufacturer, u.model, u.rows, u.published]),
    ),
    "### CamerasCovered entries that match no product (kept as text, never made into products)\n",
    table(
      ["Manufacturer", "Model", "Rows", "Published"],
      report.unresolvedCovered.map((u) => [u.manufacturer, u.model, u.rows, u.published]),
    ),
    "### Published in the library but no site descriptor (not on the site today; would appear after cutover)\n",
    table(["Document", "Identifier"], report.publishedWithoutDescriptor.map((d) => [d.title, d.identifier])),
    "### Site descriptors with no library row (would disappear at cutover)\n",
    list(report.descriptorsWithoutRow),
    "## Series\n",
    list(report.seriesNotes),
    "## Redirects\n",
    "### Redirects from a URL a new page will use\n",
    list(report.redirectClashes),
  ].join("\n");
}
