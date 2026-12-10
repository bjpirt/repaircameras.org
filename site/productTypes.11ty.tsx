import { MainTemplate } from "@components/MainTemplate";
import type { TypePage } from "../lib/catalog.ts";

// A product type's makes, e.g. /film-cameras/
export const data = {
  pagination: { data: "catalog.types", size: 1, alias: "typePage", addAllPagesToCollections: true },
  eleventyComputed: {
    permalink: ({ typePage }: { typePage: TypePage }) => typePage.url,
    title: ({ typePage }: { typePage: TypePage }) => typePage.title,
  },
};

export function render({ typePage, page, collections }: any) {
  const { title, makes }: TypePage = typePage;
  return (
    <MainTemplate title={title} page={page} allPages={collections.all}>
      <h3>{title}</h3>
      <ul class="linkList">
        {makes.map((m) => (
          <li>
            <a href={m.url}>{m.make.name}</a>
          </li>
        ))}
      </ul>
    </MainTemplate>
  );
}
