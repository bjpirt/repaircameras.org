import { EditPageLink } from "@components/EditPageLink";
import { MainTemplate } from "@components/MainTemplate";
import { renderMarkdown } from "../lib/markdown.ts";
import type { MakePage } from "../lib/catalog.ts";

// A make and all its products, grouped by type, e.g. /products/nikon/
export const data = {
  pagination: { data: "catalog.makes", size: 1, alias: "makePage", addAllPagesToCollections: true },
  eleventyComputed: {
    permalink: ({ makePage }: { makePage: MakePage }) => makePage.url,
    title: ({ makePage }: { makePage: MakePage }) => makePage.title,
  },
};

export function render({ makePage, page, collections }: any) {
  const { make, types }: MakePage = makePage;
  return (
    <MainTemplate title={make.name} page={page} allPages={collections.all}>
      <div class="page-title-row">
        <h2>{make.name}</h2>
        <EditPageLink page={page} />
      </div>
      {renderMarkdown(make.body)}
      {types.map((t) => (
        <>
          <h3>
            <a href={t.url}>{t.type.label}</a>
          </h3>
          <ul class="linkList">
            {t.products.map((p) => (
              <li>
                <a href={p.url}>{p.product.model}</a>
              </li>
            ))}
          </ul>
        </>
      ))}
    </MainTemplate>
  );
}
