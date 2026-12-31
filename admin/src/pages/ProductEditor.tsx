import { useCallback, useReducer } from "react";
import { Link, useParams } from "react-router";
import { useContentIndex } from "../content/ContentIndexContext";
import { useDraft } from "../drafts/DraftContext";
import { useUnsavedEdits } from "../hooks/useUnsavedEdits";
import { fetchProductRecord, productRecordChanges, type NewLinkEntry } from "../services/github-content";
import AliasesEditor from "../components/AliasesEditor";
import EditorMessages from "../components/EditorMessages";
import LeaveConfirmation from "../components/LeaveConfirmation";
import LinkCreator from "../components/LinkCreator";
import ProductSpecsEditor from "../components/ProductSpecsEditor";
import ResourcePicker from "../components/ResourcePicker";
import TroubleshootingEditor from "../components/TroubleshootingEditor";
import {
  buildAndValidate,
  createInitialState,
  productEditorReducer,
  removedSpecs,
  type ProductEditorState,
} from "./productEditorReducer";
import { useRecordLoader } from "./useRecordLoader";

const completeNewLinks = (state: ProductEditorState): NewLinkEntry[] =>
  state.newLinks.flatMap(({ id, title, url, description, thumbnailBlob }) =>
    thumbnailBlob ? [{ id, title, url, description, thumbnailBlob }] : [],
  );

// Edits a product's record: /products/{make}/{model}, as on the site. The
// documents it lists come from the library (each document's Products), so
// they're shown here but changed in the library app.
export default function ProductEditor() {
  const { make = "", model = "" } = useParams();
  const id = `${make}/${model}`;
  const { saveChanges, progress } = useDraft();
  const contentIndex = useContentIndex();
  const index = contentIndex.status === "ready" ? contentIndex.index : null;
  const [state, dispatch] = useReducer(productEditorReducer, null, createInitialState);
  const blocker = useUnsavedEdits(state.isDirty);

  useRecordLoader(
    id,
    fetchProductRecord,
    (product) => dispatch({ type: "LOAD", product }),
    (error) => dispatch({ type: "SET_ERROR", error }),
  );

  const makeName = index?.makes.find((m) => m.id === make)?.name ?? make;
  const productTypes = index?.productTypes ?? [];

  const handleSave = useCallback(async () => {
    const result = buildAndValidate(
      state,
      productTypes.map((t) => t.slug),
      new Set(index?.links.map((link) => link.id) ?? []),
      index?.specs,
    );
    if ("errors" in result) {
      dispatch({ type: "SET_VALIDATION_ERRORS", errors: result.errors });
      return;
    }
    dispatch({ type: "SAVE_START" });
    try {
      await saveChanges(
        productRecordChanges(id, result.product, completeNewLinks(state)),
        `Update product: ${makeName} ${result.product.model}`,
      );
      dispatch({ type: "SAVE_SUCCESS", saved: result.product });
    } catch (err) {
      dispatch({ type: "SET_ERROR", error: err instanceof Error ? err.message : "Failed to save" });
    }
  }, [state, id, index, productTypes, makeName, saveChanges]);

  if (state.loading) return <div className="loading">Loading product...</div>;
  if (state.error && !state.model) {
    return (
      <div className="error-screen">
        <p>{state.error}</p>
        <Link to="/products">Back to products</Link>
      </div>
    );
  }

  const documents = index?.files.filter((file) => file.products.includes(id)) ?? [];
  const relatedDocuments = index?.files.filter((file) => (file.related ?? []).includes(id)) ?? [];
  // A type the index doesn't know yet stays choosable
  const typeOptions = productTypes.some((t) => t.slug === state.productType)
    ? productTypes
    : [{ slug: state.productType, label: state.productType }, ...productTypes];

  return (
    <div className="editor-page">
      <div className="editor-header">
        <Link to="/products" className="back-link">
          Back to products
        </Link>
        <h2>Edit product</h2>
        <div className="editor-header-actions">
          <button onClick={handleSave} disabled={state.saving} className="btn-primary">
            {state.saving ? "Saving..." : "Save to draft"}
          </button>
        </div>
      </div>

      <div className="editor-status">
        {state.isDirty ? (
          <span className="status-dirty">Unsaved changes</span>
        ) : state.saveSuccess ? (
          <span className="status-clean">Saved to your draft</span>
        ) : null}
      </div>

      <EditorMessages
        error={state.error}
        validationErrors={state.validationErrors}
        saveSuccess={state.saveSuccess}
        progress={progress}
        onClearSaveSuccess={() => dispatch({ type: "CLEAR_SAVE_SUCCESS" })}
      />

      <section className="editor-section">
        <h3>Details</h3>
        <p className="item-editor-manufacturer">
          Make: <Link to={`/products/${make}`}>{makeName}</Link>
        </p>
        <div className="field-group">
          <label>
            Model
            <input
              type="text"
              value={state.model}
              onChange={(e) => dispatch({ type: "SET_FIELD", field: "model", value: e.target.value })}
            />
          </label>
          <label>
            Product type
            <select
              value={state.productType}
              onChange={(e) => dispatch({ type: "SET_FIELD", field: "productType", value: e.target.value })}
            >
              {typeOptions.map((t) => (
                <option key={t.slug} value={t.slug}>
                  {t.label}
                </option>
              ))}
            </select>
          </label>
          <div className="slug-preview">/products/{id}/</div>
        </div>
        <h4>Also known as</h4>
        <p className="field-hint">Other names it was sold under (the Nikon F55 is the N55 in the US).</p>
        <AliasesEditor
          aliases={state.aliases}
          onAdd={(alias) => dispatch({ type: "ADD_ALIAS", alias })}
          onRemove={(alias) => dispatch({ type: "REMOVE_ALIAS", alias })}
        />
      </section>

      <ProductSpecsEditor
        product={state}
        vocabularies={index?.specs}
        removed={removedSpecs(state, index?.specs)}
        notes={state.checked.productType === state.productType ? state.checked.notes : undefined}
        onAdd={(field, slug) => dispatch({ type: "ADD_SPEC", field, slug })}
        onRemove={(field, slug) => dispatch({ type: "REMOVE_SPEC", field, slug })}
        onType={(field, value) => dispatch({ type: "SET_FIELD", field, value })}
      />

      <section className="editor-section">
        <h3>Description</h3>
        <textarea
          className="editor-textarea"
          aria-label="Description"
          value={state.body}
          onChange={(e) => dispatch({ type: "SET_FIELD", field: "body", value: e.target.value })}
          rows={8}
          placeholder="Description (markdown)..."
        />
      </section>

      <section className="editor-section">
        <h3>Documents</h3>
        <p className="field-hint">
          Which documents are listed here is set on each document in the library, not here.
        </p>
        {documents.length === 0 ? (
          <p className="content-empty">No documents list this product yet.</p>
        ) : (
          <ul className="product-documents">
            {documents.map((file) => (
              <li key={file.id}>
                <Link to={`/files/${file.id}`}>{file.title}</Link>
              </li>
            ))}
          </ul>
        )}
        {relatedDocuments.length > 0 && (
          <>
            <h4>Related documents</h4>
            <ul className="product-documents">
              {relatedDocuments.map((file) => (
                <li key={file.id}>
                  <Link to={`/files/${file.id}`}>{file.title}</Link>
                </li>
              ))}
            </ul>
          </>
        )}
      </section>

      <section className="editor-section">
        <h3>Links</h3>
        <ResourcePicker
          resources={index?.links ?? []}
          selectedIds={state.relatedLinks}
          placeholder="Search links on the site..."
          onAdd={(linkId) => dispatch({ type: "ADD_RELATED_LINK", linkId })}
          onRemove={(linkId) => dispatch({ type: "REMOVE_RELATED_LINK", linkId })}
        />
        {state.newLinks.map((link, i) => (
          <LinkCreator
            key={i}
            link={link}
            index={i}
            onUpdate={(index, field, value) => dispatch({ type: "UPDATE_NEW_LINK", index, field, value })}
            onSetThumbnail={(index, blob, preview) => dispatch({ type: "SET_NEW_LINK_THUMBNAIL", index, blob, preview })}
            onRemove={(index) => dispatch({ type: "REMOVE_NEW_LINK", index })}
          />
        ))}
        <div className="editor-add-buttons">
          <button type="button" className="btn-secondary btn-small" onClick={() => dispatch({ type: "ADD_NEW_LINK" })}>
            + Add a new link
          </button>
        </div>
      </section>

      <section className="editor-section">
        <h3>Troubleshooting</h3>
        <TroubleshootingEditor
          entries={state.troubleshooting}
          onUpdate={(index, field, value) => dispatch({ type: "UPDATE_TROUBLESHOOTING", index, field, value })}
          onRemove={(index) => dispatch({ type: "REMOVE_TROUBLESHOOTING", index })}
          onAdd={() => dispatch({ type: "ADD_TROUBLESHOOTING" })}
        />
      </section>

      <LeaveConfirmation blocker={blocker} />
    </div>
  );
}
