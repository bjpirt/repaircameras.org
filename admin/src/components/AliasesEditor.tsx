import { useState } from "react";

interface Props {
  aliases: string[];
  onAdd: (alias: string) => void;
  onRemove: (alias: string) => void;
}

// Other names a model was sold under, e.g. the Nikon F55 is the N55 in the US
export default function AliasesEditor({ aliases, onAdd, onRemove }: Props) {
  const [draft, setDraft] = useState("");

  const add = () => {
    if (!draft.trim()) return;
    onAdd(draft);
    setDraft("");
  };

  return (
    <div className="aliases-editor">
      {aliases.length > 0 && (
        <div className="link-chips">
          {aliases.map((alias) => (
            <span key={alias} className="pdf-chip">
              {alias}
              <button
                type="button"
                className="pdf-chip-remove"
                onClick={() => onRemove(alias)}
                aria-label={`Remove ${alias}`}
              >
                ×
              </button>
            </span>
          ))}
        </div>
      )}
      <div className="aliases-editor-add">
        <input
          type="text"
          value={draft}
          aria-label="Another name"
          placeholder="e.g. N55"
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              add();
            }
          }}
        />
        <button type="button" className="btn-secondary btn-small" onClick={add}>
          Add name
        </button>
      </div>
    </div>
  );
}
