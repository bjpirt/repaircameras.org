import type { ProductPage } from "../lib/catalog";
import { FEW, type MakeLayout, type MakeList } from "../lib/makePage";
import { relatedFilesFor } from "../lib/relatedFiles";
import { thumbnailUrl } from "../lib/thumbnails";
import type IaFile from "../lib/types/IaFile";

const documents = (n: number) => `${n} ${n === 1 ? "document" : "documents"}`;

// A list's first few products, the rest hidden for the filter to find
function ProductList({ products }: { products: ProductPage[] }) {
  return (
    <ul class="productGrid">
      {products.map(({ product, url, documents: covering }, i) => (
        <li data-names={[product.model, ...product.aliases].join(" / ")} hidden={i >= FEW ? true : undefined}>
          <a href={url}>{product.model}</a>
          {covering.length > 0 ? (
            <span class="searchCount" title={documents(covering.length)}>
              {String(covering.length)}
            </span>
          ) : undefined}
        </li>
      ))}
    </ul>
  );
}

const allLink = ({ all, products }: MakeList) =>
  all ? (
    <a class="makeAll" href={all} data-make-all>
      All {String(products.length)}
    </a>
  ) : undefined;

// A make with many products: a section for each type, split by style
export function ManyProducts({ make, layout }: { make: string; layout: MakeLayout }) {
  return (
    <>
      <form class="makeFilter" data-make-filter hidden>
        <input
          type="search"
          aria-label={`Filter ${make}'s products`}
          placeholder={`Filter ${make}'s ${layout.products} products`}
          autocapitalize="off"
          spellcheck="false"
        />
        <span class="searchCount" role="status"></span>
      </form>
      <div class="searchLayout">
        <nav class="makeNav" aria-label="On this page" data-make-nav>
          <ul>
            {layout.sections.map(({ id, title, count, lists }) => (
              <li>
                <a href={`#${id}`}>
                  <b>{title}</b>
                  <span class="searchCount">{String(count)}</span>
                </a>
                {lists.length > 1 ? (
                  <ul>
                    {lists.map((list) => (
                      <li>
                        <a href={`#${list.id}`}>
                          <span>{list.style}</span>
                          <span class="searchCount">{String(list.products.length)}</span>
                        </a>
                      </li>
                    ))}
                  </ul>
                ) : undefined}
              </li>
            ))}
          </ul>
        </nav>
        <div class="searchResults">
          {layout.sections.map(({ id, title, url, count, lists }) => (
            <section id={id} data-make-section>
              <div class="makeHeading">
                <h3>
                  <a href={url}>{title}</a> <span class="searchCount">{String(count)}</span>
                </h3>
                {lists.length === 1 && !lists[0].style ? allLink(lists[0]) : undefined}
              </div>
              {lists.map((list) =>
                list.style ? (
                  <div id={list.id} data-make-section>
                    <div class="makeHeading">
                      <h4>
                        {list.style} <span class="searchCount">{String(list.products.length)}</span>
                      </h4>
                      {allLink(list)}
                    </div>
                    <ProductList products={list.products} />
                  </div>
                ) : (
                  <ProductList products={list.products} />
                ),
              )}
            </section>
          ))}
        </div>
      </div>
    </>
  );
}

type FewProps = {
  layout: MakeLayout;
  ia: Record<string, IaFile>;
  // Labels by slug
  styles: Record<string, string>;
  docTypes: Record<string, string>;
};

// A make with a few: every product with its documents, so there's no need to
// open its page to reach them
export function FewProducts({ layout, ia, styles, docTypes }: FewProps) {
  return (
    <>
      {layout.sections.map(({ title, url, count, lists }) => (
        <section>
          <h3>
            <a href={url}>{title}</a> <span class="searchCount">{String(count)}</span>
          </h3>
          {lists
            .flatMap((l) => l.products)
            .map(({ product, url, documents: covering, related }) => (
              <div class="makeProduct">
                <div class="makeHeading">
                  <h4>
                    <a href={url}>{product.model}</a>{" "}
                    <span class="searchDetail">{(product.styles ?? []).map((s) => styles[s]).join(", ")}</span>
                  </h4>
                  <span class="searchCount">
                    {covering.length > 0 || related.length === 0
                      ? documents(covering.length)
                      : `${related.length} related ${related.length === 1 ? "document" : "documents"}`}
                  </span>
                </div>
                {relatedFilesFor(covering, ia).map((file) => (
                  <a class="makeDocument" href={file.url}>
                    <img src={thumbnailUrl(file.thumbnail)} alt="" loading="lazy" />
                    <span>{file.title}</span>
                    <span class="searchDetail">{docTypes[file.docType ?? ""] ?? ""}</span>
                  </a>
                ))}
              </div>
            ))}
        </section>
      ))}
    </>
  );
}
