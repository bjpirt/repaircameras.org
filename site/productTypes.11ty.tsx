import { MainTemplate } from "@components/MainTemplate";
import { countLine, type BrowseLink, type TypeBrowse } from "../lib/browse.ts";

// A product type's styles, mounts, film, makes and most documented products,
// e.g. /film-cameras/
export const data = {
  pagination: { data: "catalog.browse.types", size: 1, alias: "typeBrowse", addAllPagesToCollections: true },
  eleventyComputed: {
    permalink: ({ typeBrowse }: { typeBrowse: TypeBrowse }) => typeBrowse.page.url,
    title: ({ typeBrowse }: { typeBrowse: TypeBrowse }) => typeBrowse.page.title,
  },
};

const linkSection = (heading: string, links: BrowseLink[]) =>
  links.length > 0 ? (
    <section>
      <h3>{heading}</h3>
      <ul class="productGrid">
        {links.map((link) => (
          <li>
            <a href={link.url}>{link.label}</a>
            <span class="searchCount">{String(link.count)}</span>
          </li>
        ))}
      </ul>
    </section>
  ) : undefined;

export function render({ typeBrowse, page, collections }: any) {
  const { page: { title }, products, styles, mounts, film, makes, mostDocumented }: TypeBrowse = typeBrowse;
  return (
    <MainTemplate title={title} page={page} allPages={collections.all}>
      <div class="browsePage">
        <h2>{title}</h2>
        <p class="browseIntro">{countLine(products, title)}</p>
        {styles.length > 0 ? (
          <section>
            <h3>By style</h3>
            <div class="styleTiles">
              {styles.map((style) => (
                <a href={style.url}>
                  <span class="styleTileName">
                    <b>{style.label}</b>
                    <span class="searchCount">{String(style.products.length)}</span>
                  </span>
                  <span class="searchDetail">{style.examples.join(", ")}</span>
                </a>
              ))}
            </div>
          </section>
        ) : undefined}
        {linkSection("By lens mount", mounts)}
        {linkSection("By film", film)}
        {linkSection("By make", makes)}
        {mostDocumented.length > 0 ? (
          <section>
            <h3>Most documented</h3>
            <div class="searchList">
              {mostDocumented.map((p) => (
                <a class="searchRow" href={p.url}>
                  <b>{p.title}</b>
                  <span class="searchCount">
                    {`${p.documents.length} ${p.documents.length === 1 ? "document" : "documents"}`}
                  </span>
                </a>
              ))}
            </div>
          </section>
        ) : undefined}
      </div>
    </MainTemplate>
  );
}
