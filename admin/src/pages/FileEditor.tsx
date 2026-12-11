import { Link, useParams } from "react-router";
import { useContentIndex } from "../content/ContentIndexContext";

// A document on the Internet Archive, as the site shows it: /files/{id}, as on
// the site. Documents come from the importer's library, which owns their
// details and which products list them, so this page only shows them.
export default function FileEditor() {
  const { id = "" } = useParams();
  const contentIndex = useContentIndex();

  if (contentIndex.status === "loading") return <div className="loading">Loading file...</div>;
  if (contentIndex.status === "error") return <div className="save-error">{contentIndex.message}</div>;

  const { files, products } = contentIndex.index;
  const file = files.find((f) => f.id === id);
  if (!file) {
    return (
      <div className="error-screen">
        <p>There's no file called "{id}" on the site.</p>
        <Link to="/files">Back to files</Link>
      </div>
    );
  }

  const productName = (productId: string) => {
    const product = products.find((p) => p.id === productId);
    return product ? `${product.makeName} ${product.model}` : productId;
  };
  const archiveUrl = `https://archive.org/details/${file.identifier}`;
  // One of its two product lists: what it covers (Products) and what it's
  // useful for without covering it (RelatedProducts)
  const listSection = (heading: string, ids: string[], empty: string) => (
    <section className="editor-section">
      <h3>{heading}</h3>
      {ids.length === 0 ? (
        <p className="content-empty">{empty}</p>
      ) : (
        <ul className="product-documents">
          {ids.map((productId) => (
            <li key={productId}>
              <Link to={`/products/${productId}`}>{productName(productId)}</Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  );

  return (
    <div className="editor-page">
      <div className="editor-header">
        <Link to="/files" className="back-link">
          Back to files
        </Link>
        <h2>{file.title}</h2>
      </div>

      <p className="field-hint">
        Documents come from the library: their details, and which products list them, are corrected there.
      </p>

      <section className="editor-section">
        <h3>Details</h3>
        <dl className="file-details">
          {file.description && (
            <>
              <dt>Description</dt>
              <dd>{file.description}</dd>
            </>
          )}
          <dt>On the Internet Archive</dt>
          <dd>
            <a href={archiveUrl} target="_blank" rel="noopener noreferrer">
              {file.identifier}
            </a>{" "}
            ({file.file})
          </dd>
          {file.publication && (
            <>
              <dt>Issue of</dt>
              <dd>
                <Link to={`/publications/${file.publication}`}>{file.publication}</Link>
                {[file.date, file.issue].filter(Boolean).length > 0 && ` (${[file.date, file.issue].filter(Boolean).join(", ")})`}
              </dd>
            </>
          )}
          <dt>Thumbnail</dt>
          <dd>{file.hasThumbnail ? "Yes" : "Not yet: the site shows a placeholder"}</dd>
        </dl>
      </section>

      {listSection(
        "Covers",
        file.products,
        file.library
          ? "This file covers no product, so the site lists it in the Library."
          : "This file covers no product.",
      )}
      {listSection("Related to", file.related ?? [], "No related products.")}
    </div>
  );
}
