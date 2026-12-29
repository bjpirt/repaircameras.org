import { filterValues, type BrowseSection } from "../lib/browse";

type Props = {
  sections: BrowseSection[];
  // What a product is called: its model under its make, or its full name
  name: "model" | "title";
  // Whether lib/listFilter/ can filter and sort them
  filtered?: boolean;
};

// Products in boxes under headings, each with how many documents cover it
export function ProductSections({ sections, name, filtered = false }: Props) {
  return (
    <div class="productSections" data-list={filtered ? "" : undefined}>
      {sections.map((section) => (
        <section data-second={String(section.second)}>
          <h3>
            {section.url ? <a href={section.url}>{section.title}</a> : section.title}{" "}
            <span class="searchCount" data-count>
              {String(section.products.length)}
            </span>
          </h3>
          <ul class="productGrid">
            {section.products.map(({ page, second }) => (
              <li
                data-id={page.id}
                data-second={String(second)}
                data-make={filterValues(page, "make").join(" ")}
                data-film={filterValues(page, "film").join(" ")}
                data-mount={filterValues(page, "mount").join(" ")}
              >
                <a href={page.url}>{name === "model" ? page.product.model : page.title}</a>
                {page.documents.length > 0 ? (
                  <span
                    class="searchCount"
                    title={`${page.documents.length} ${page.documents.length === 1 ? "document" : "documents"}`}
                  >
                    {String(page.documents.length)}
                  </span>
                ) : undefined}
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}
