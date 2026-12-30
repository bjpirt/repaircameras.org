import { MainTemplate } from "@components/MainTemplate";
import { MakeProducts } from "@components/MakeProducts";
import { renderMarkdown } from "../lib/markdown.ts";
import { makeUrl, type MakeTypePage } from "../lib/catalog.ts";
import { MAKE_FILTER_SCRIPT_URL } from "../lib/makeFilter/makeFilter.ts";
import { layOutMakeType, makeSummary } from "../lib/makePage.ts";

// A make's products of one type, e.g. /film-cameras/nikon/, laid out as on the
// make's own page
export const data = {
  pagination: { data: "catalog.makeTypes", size: 1, alias: "makeType", addAllPagesToCollections: true },
  eleventyComputed: {
    permalink: ({ makeType }: { makeType: MakeTypePage }) => makeType.url,
    title: ({ makeType }: { makeType: MakeTypePage }) => makeType.title,
  },
};

export function render({ makeType, taxonomy, ia, page, collections }: any) {
  const { make, type }: MakeTypePage = makeType;
  const layout = layOutMakeType(makeType, taxonomy);
  return (
    <MainTemplate
      title={`${make.name} ${type.label}`}
      page={page}
      allPages={collections.all}
      pageScripts={layout.few ? undefined : <script src={MAKE_FILTER_SCRIPT_URL} defer></script>}
    >
      <div class={layout.few ? "browsePage makePage-few" : "browsePage"}>
        <div class="page-title-row">
          <h2>
            {make.name} {type.label.toLowerCase()}
          </h2>
        </div>
        <p class="browseIntro">
          {makeSummary(layout, make.aliases)} · <a href={makeUrl(make.id)}>Everything from {make.name}</a>
        </p>
        {renderMarkdown(make.body)}
        <MakeProducts make={make} layout={layout} ia={ia} taxonomy={taxonomy} />
      </div>
    </MainTemplate>
  );
}
