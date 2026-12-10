import { useCallback, useReducer } from "react";
import { Link, useParams } from "react-router";
import { useContentIndex } from "../content/ContentIndexContext";
import { useDraft } from "../drafts/DraftContext";
import { useUnsavedEdits } from "../hooks/useUnsavedEdits";
import { fetchMakeRecord, makeRecordChanges } from "../services/github-content";
import AliasesEditor from "../components/AliasesEditor";
import EditorMessages from "../components/EditorMessages";
import LeaveConfirmation from "../components/LeaveConfirmation";
import { buildAndValidate, createInitialState, makeEditorReducer, makeSaveMessage } from "./makeEditorReducer";
import { useRecordLoader } from "./useRecordLoader";

// Edits a make's name, other names and description: /products/{make}, as on
// the site. Its products are listed with links to edit them.
export default function MakeEditor() {
  const { make: id = "" } = useParams();
  const { saveChanges, progress } = useDraft();
  const contentIndex = useContentIndex();
  const index = contentIndex.status === "ready" ? contentIndex.index : null;
  const [state, dispatch] = useReducer(makeEditorReducer, null, createInitialState);
  const blocker = useUnsavedEdits(state.isDirty);

  useRecordLoader(
    id,
    fetchMakeRecord,
    (make) => dispatch({ type: "LOAD", make }),
    (error) => dispatch({ type: "SET_ERROR", error }),
  );

  const handleSave = useCallback(async () => {
    const result = buildAndValidate(state);
    if ("errors" in result) {
      dispatch({ type: "SET_VALIDATION_ERRORS", errors: result.errors });
      return;
    }
    dispatch({ type: "SAVE_START" });
    try {
      await saveChanges(makeRecordChanges(id, result.make), makeSaveMessage(result.make.name, state.savedName));
      dispatch({ type: "SAVE_SUCCESS", saved: result.make });
    } catch (err) {
      dispatch({ type: "SET_ERROR", error: err instanceof Error ? err.message : "Failed to save" });
    }
  }, [state, id, saveChanges]);

  if (state.loading) return <div className="loading">Loading make...</div>;
  if (state.error && state.savedName === null) {
    return (
      <div className="error-screen">
        <p>{state.error}</p>
        <Link to="/products">Back to products</Link>
      </div>
    );
  }

  const products = index?.products.filter((p) => p.make === id) ?? [];
  const typeLabel = (slug: string) => index?.productTypes.find((t) => t.slug === slug)?.label ?? slug;
  const byType = [...new Set(products.map((p) => p.productType))].map((type) => ({
    type,
    products: products.filter((p) => p.productType === type),
  }));

  return (
    <div className="editor-page">
      <div className="editor-header">
        <Link to="/products" className="back-link">
          Back to products
        </Link>
        <h2>Edit make</h2>
        <div className="editor-header-actions">
          <button onClick={handleSave} disabled={state.saving} className="btn-primary">
            {state.saving ? "Saving..." : "Save to draft"}
          </button>
        </div>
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
        <div className="field-group">
          <label>
            Name
            <input type="text" value={state.name} onChange={(e) => dispatch({ type: "SET_NAME", name: e.target.value })} />
          </label>
          <div className="slug-preview">/products/{id}/</div>
        </div>
        <h4>Also known as</h4>
        <p className="field-hint">Other names in filenames and documents that mean this make (Fujica means Fuji).</p>
        <AliasesEditor
          aliases={state.aliases}
          onAdd={(alias) => dispatch({ type: "ADD_ALIAS", alias })}
          onRemove={(alias) => dispatch({ type: "REMOVE_ALIAS", alias })}
        />
      </section>

      <section className="editor-section">
        <h3>Description</h3>
        <textarea
          className="editor-textarea"
          aria-label="Description"
          value={state.body}
          onChange={(e) => dispatch({ type: "SET_BODY", body: e.target.value })}
          rows={5}
          placeholder="Shown above the list of products (markdown, optional)"
        />
      </section>

      <section className="editor-section">
        <h3>Products</h3>
        {byType.map(({ type, products }) => (
          <div key={type}>
            <h4>{typeLabel(type)}</h4>
            <ul className="manufacturer-models">
              {products.map((product) => (
                <li key={product.id}>
                  <Link to={`/products/${product.id}`}>{product.model}</Link>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </section>

      <LeaveConfirmation blocker={blocker} />
    </div>
  );
}
