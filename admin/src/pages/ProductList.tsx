import { useState } from "react";
import { Link } from "react-router";
import { useContentIndex } from "../content/ContentIndexContext";
import { searchProducts, type MakeGroup } from "../content/search";
import ContentTabs from "../components/ContentTabs";
import "./ContentList.css";

// Every make and its products, searchable, with links to edit them. Built from
// the content index, so it reflects the last deploy. Products and makes are
// created by the importer, with the first document about them.
export default function ProductList() {
  const contentIndex = useContentIndex();
  const [query, setQuery] = useState("");

  return (
    <div className="content-list">
      <div className="content-list-header">
        <ContentTabs />
      </div>
      <p className="content-list-note">
        New products and makes arrive with the first document about them, from the library.
      </p>

      <input
        type="search"
        className="content-filter"
        aria-label="Search products"
        placeholder="Search products by make, model or other name..."
        value={query}
        onChange={(e) => setQuery(e.target.value)}
      />

      {contentIndex.status === "loading" && <div className="loading">Loading products...</div>}
      {contentIndex.status === "error" && <div className="save-error">{contentIndex.message}</div>}
      {contentIndex.status === "ready" && (
        <Results
          groups={searchProducts(contentIndex.index.makes, contentIndex.index.products, query)}
          typeLabel={(slug) => contentIndex.index.productTypes.find((t) => t.slug === slug)?.label ?? slug}
        />
      )}
    </div>
  );
}

function Results({ groups, typeLabel }: { groups: MakeGroup[]; typeLabel: (slug: string) => string }) {
  if (groups.length === 0) return <p className="content-empty">Nothing matches your search.</p>;

  return (
    <>
      {groups.map(({ make, products }) => (
        <section key={make.id} className="content-group">
          <h3 className="content-group-name">
            <Link to={`/products/${make.id}`}>{make.name}</Link>
          </h3>
          <div className="content-cards">
            {products.map((product) => (
              <Link key={product.id} to={`/products/${product.id}`} className="content-card">
                <span className="content-card-title">{product.model}</span>
                <span className="content-card-aliases">
                  {[typeLabel(product.productType), ...product.aliases].join(", ")}
                </span>
              </Link>
            ))}
          </div>
        </section>
      ))}
    </>
  );
}
