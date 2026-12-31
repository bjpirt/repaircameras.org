import { MainTemplate } from "@components/MainTemplate";
import { MAKES_URL, type Catalog, type MakePage } from "../lib/catalog.ts";

// Every make, at /products/
export const data = { permalink: MAKES_URL, title: "Makes" };

const productCount = ({ types }: MakePage) => types.reduce((n, t) => n + t.products.length, 0);

export function render({ catalog, page, collections }: { catalog: Catalog } & any) {
  return (
    <MainTemplate title="Makes" page={page} allPages={collections.all}>
      <div class="browsePage">
        <h1>Makes A–Z</h1>
        <p class="browseIntro">{String(catalog.makes.length)} makes, with how many products we have for each</p>
        <ul class="productGrid">
          {catalog.makes.map((m: MakePage) => (
            <li>
              <a href={m.url}>{m.make.name}</a>
              <span class="searchCount">{String(productCount(m))}</span>
            </li>
          ))}
        </ul>
      </div>
    </MainTemplate>
  );
}
