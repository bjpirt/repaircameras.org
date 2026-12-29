import { ListFilters, ListSort } from "@components/ListFilters";
import { MainTemplate } from "@components/MainTemplate";
import { ProductSections } from "@components/ProductSections";
import { countLine, type Browse, type StylePage } from "../lib/browse.ts";
import { typeUrl } from "../lib/catalog.ts";
import { LIST_FILTER_SCRIPT_URL } from "../lib/listFilter/listFilter.ts";

// The products of a style, by make, e.g. /film-cameras/styles/tlr/
export const data = {
  pagination: { data: "catalog.browse.styles", size: 1, alias: "stylePage", addAllPagesToCollections: true },
  eleventyComputed: {
    permalink: ({ stylePage }: { stylePage: StylePage }) => stylePage.url,
    title: ({ stylePage }: { stylePage: StylePage }) => stylePage.title,
    breadcrumb: ({ stylePage }: { stylePage: StylePage }) => stylePage.label,
    trail: ({ stylePage: { type } }: { stylePage: StylePage }) => [{ title: type.label, url: typeUrl(type.slug) }],
  },
};

export function render({ stylePage, catalog, page, collections }: any) {
  const { type, slug, title, description, products, sections, orders, filters }: StylePage = stylePage;
  const others = (catalog.browse as Browse).styles.filter((s) => s.type.slug === type.slug && s.slug !== slug);
  return (
    <MainTemplate
      title={title}
      page={page}
      allPages={collections.all}
      pageScripts={<script src={LIST_FILTER_SCRIPT_URL} defer></script>}
    >
      <div class="browsePage">
        <div class="page-title-row">
          <h2>{title}</h2>
          <ListSort orders={orders} />
        </div>
        {description ? <p>{description}</p> : undefined}
        <p class="browseIntro">
          {countLine(products, type.label)}. The number beside each is how many documents cover it.
        </p>
        <p class="browseIntro" role="status" data-list-status></p>
        <div class="searchLayout">
          <aside class="browseAside">
            <ListFilters filters={filters} />
            {others.length > 0 ? (
              <nav aria-label="Other styles">
                <h3>Other styles</h3>
                <ul>
                  {others.map((s) => (
                    <li>
                      <a href={s.url}>{s.label}</a>
                    </li>
                  ))}
                </ul>
              </nav>
            ) : undefined}
          </aside>
          <div class="searchResults">
            <ProductSections sections={sections} name="model" filtered />
          </div>
        </div>
      </div>
    </MainTemplate>
  );
}
