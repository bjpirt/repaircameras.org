import { MainTemplate } from "@components/MainTemplate";
import { renderMarkdown } from "../lib/markdown.ts";
import { makeUrl, type MakeTypePage } from "../lib/catalog.ts";

// A make's products of one type, e.g. /film-cameras/nikon/
export const data = {
  pagination: { data: "catalog.makeTypes", size: 1, alias: "makeType", addAllPagesToCollections: true },
  eleventyComputed: {
    permalink: ({ makeType }: { makeType: MakeTypePage }) => makeType.url,
    title: ({ makeType }: { makeType: MakeTypePage }) => makeType.title,
  },
};

export function render({ makeType, page, collections }: any) {
  const { make, type, products }: MakeTypePage = makeType;
  return (
    <MainTemplate title={`${make.name} ${type.label}`} page={page} allPages={collections.all}>
      <div class="page-title-row">
        <h3>
          {make.name} {type.label}
        </h3>
      </div>
      {renderMarkdown(make.body)}
      <ul class="linkList">
        {products.map((p) => (
          <li>
            <a href={p.url}>{p.product.model}</a>
          </li>
        ))}
      </ul>
      <p>
        <a href={makeUrl(make.id)}>Everything from {make.name}</a>
      </p>
    </MainTemplate>
  );
}
