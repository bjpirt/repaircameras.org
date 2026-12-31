import { EditPageLink } from "@components/EditPageLink";
import { MainTemplate } from "@components/MainTemplate";
import { MakeProducts } from "@components/MakeProducts";
import { renderMarkdown } from "../lib/markdown.ts";
import type { MakePage } from "../lib/catalog.ts";
import { MAKE_FILTER_SCRIPT_URL } from "../lib/makeFilter/makeFilter.ts";
import { layOutMake, makeSummary } from "../lib/makePage.ts";

// A make and all its products, e.g. /products/nikon/: each with its documents,
// or for a make with many, sections by type and style (lib/makePage.ts)
export const data = {
  pagination: { data: "catalog.makes", size: 1, alias: "makePage", addAllPagesToCollections: true },
  eleventyComputed: {
    permalink: ({ makePage }: { makePage: MakePage }) => makePage.url,
    title: ({ makePage }: { makePage: MakePage }) => makePage.title,
  },
};

export function render({ makePage, taxonomy, ia, page, collections }: any) {
  const { make }: MakePage = makePage;
  const layout = layOutMake(makePage, taxonomy);
  return (
    <MainTemplate
      title={make.name}
      page={page}
      allPages={collections.all}
      pageScripts={layout.few ? undefined : <script src={MAKE_FILTER_SCRIPT_URL} defer></script>}
    >
      <div class={layout.few ? "browsePage makePage-few" : "browsePage"}>
        <div class="page-title-row">
          <h1>{make.name}</h1>
          <EditPageLink page={page} />
        </div>
        <p class="browseIntro">{makeSummary(layout, make.aliases)}</p>
        {renderMarkdown(make.body)}
        <MakeProducts make={make} layout={layout} ia={ia} taxonomy={taxonomy} />
      </div>
    </MainTemplate>
  );
}
