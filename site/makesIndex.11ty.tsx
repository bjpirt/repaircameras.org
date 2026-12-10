import { MainTemplate } from "@components/MainTemplate";
import { MAKES_URL, type Catalog } from "../lib/catalog.ts";

// Every make, at /products/
export const data = { permalink: MAKES_URL, title: "Makes" };

export function render({ catalog, page, collections }: { catalog: Catalog } & any) {
  return (
    <MainTemplate title="Makes" page={page} allPages={collections.all}>
      <h3>Makes</h3>
      <ul class="linkList">
        {catalog.makes.map((m) => (
          <li>
            <a href={m.url}>{m.make.name}</a>
          </li>
        ))}
      </ul>
    </MainTemplate>
  );
}
