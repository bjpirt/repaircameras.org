import { ListFilters, ListSort } from "@components/ListFilters";
import { MainTemplate } from "@components/MainTemplate";
import { ProductSections } from "@components/ProductSections";
import { countLine, type MountPage } from "../lib/browse.ts";
import { typeUrl } from "../lib/catalog.ts";
import { LIST_FILTER_SCRIPT_URL } from "../lib/listFilter/listFilter.ts";

// A mount's lenses, by style, and the bodies that take it, e.g.
// /lenses/mounts/nikon-f/
export const data = {
  pagination: { data: "catalog.browse.mounts", size: 1, alias: "mountPage", addAllPagesToCollections: true },
  eleventyComputed: {
    permalink: ({ mountPage }: { mountPage: MountPage }) => mountPage.url,
    title: ({ mountPage }: { mountPage: MountPage }) => `${mountPage.label} mount`,
    trail: () => [{ title: "Lenses", url: typeUrl("lenses") }],
  },
};

export function render({ mountPage, page, collections }: any) {
  const { label, note, lenses, sections, orders, filters, bodies, bodyCount }: MountPage = mountPage;
  return (
    <MainTemplate
      title={`${label} mount`}
      page={page}
      allPages={collections.all}
      pageScripts={<script src={LIST_FILTER_SCRIPT_URL} defer></script>}
    >
      <div class="browsePage">
        <div class="page-title-row">
          <h2>{label} mount</h2>
          <ListSort orders={orders} />
        </div>
        {note ? <p>{note}</p> : undefined}
        <p class="browseIntro">
          {countLine(lenses, "Lenses")}
          {bodyCount > 0 ? (
            <>
              , and <a href="#cameras">{String(bodyCount)} {bodyCount === 1 ? "camera" : "cameras"}</a>
            </>
          ) : undefined}
          . The number beside each is how many documents cover it.
        </p>
        <p class="browseIntro" role="status" data-list-status></p>
        <div class="searchLayout">
          {filters.length > 0 ? (
            <aside class="browseAside">
              <ListFilters filters={filters} />
            </aside>
          ) : undefined}
          <div class="searchResults">
            <ProductSections sections={sections} name="title" filtered />
            {bodyCount > 0 ? (
              <>
                <h2 id="cameras">Cameras that take them</h2>
                <ProductSections sections={bodies} name="model" />
              </>
            ) : undefined}
          </div>
        </div>
      </div>
    </MainTemplate>
  );
}
