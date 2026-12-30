import type { Make } from "../lib/schemas/records";
import type { Taxonomy } from "../lib/schemas/taxonomy";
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

const navLink = (id: string, label: JSX.Element, count: number) => (
  <a href={`#${id}`}>
    {label}
    <span class="searchCount">{String(count)}</span>
  </a>
);
const styleLinks = (lists: MakeList[]) =>
  lists.map((list) => <li>{navLink(list.id, <span>{list.style}</span>, list.products.length)}</li>);

// A make with many products: a section for each type, split by style
export function ManyProducts({ make, layout }: { make: string; layout: MakeLayout }) {
  return (
    <>
      <form class="makeFilter" data-make-filter hidden>
        <input
          type="search"
          aria-label={`Filter ${make}'s products`}
          placeholder={`Filter ${layout.products} products`}
          autocapitalize="off"
          spellcheck="false"
        />
        <span class="searchCount" role="status"></span>
      </form>
      <div class="searchLayout">
        {layout.sections.some((s) => s.url || s.lists.length > 1) ? (
          <nav class="makeNav" aria-label="On this page" data-make-nav>
            <ul>
              {layout.sections.map(({ id, title, url, count, lists }) =>
                url ? (
                  <li>
                    {navLink(id, <b>{title}</b>, count)}
                    {lists.length > 1 ? <ul>{styleLinks(lists)}</ul> : undefined}
                  </li>
                ) : (
                  styleLinks(lists)
                ),
              )}
            </ul>
          </nav>
        ) : undefined}
        <div class="searchResults">
          {layout.sections.map(({ id, title, url, count, lists }) => (
            <section id={id} data-make-section>
              <div class="makeHeading">
                {url ? (
                  <h3>
                    <a href={url}>{title}</a> <span class="searchCount">{String(count)}</span>
                  </h3>
                ) : undefined}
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
          {url ? (
            <h3>
              <a href={url}>{title}</a> <span class="searchCount">{String(count)}</span>
            </h3>
          ) : undefined}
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

type Props = { make: Make; layout: MakeLayout; ia: Record<string, IaFile>; taxonomy: Taxonomy };

// Whichever suits how many there are
export function MakeProducts({ make, layout, ia, taxonomy }: Props) {
  if (!layout.few) return <ManyProducts make={make.name} layout={layout} />;
  return (
    <>
      <FewProducts
        layout={layout}
        ia={ia}
        styles={Object.fromEntries(taxonomy.styles.flatMap((t) => t.styles.map((s) => [s.slug, s.label])))}
        docTypes={Object.fromEntries(taxonomy["doc-types"].map((d) => [d.slug, d.display]))}
      />
      <p class="makeContribute">
        <b>Have a {make.name} document we don't?</b> <a href="/contributing/">Contribute it</a>
      </p>
    </>
  );
}
