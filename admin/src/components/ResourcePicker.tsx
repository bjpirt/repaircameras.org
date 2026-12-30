import { useEffect, useRef, useState } from "react";

interface Resource {
  id: string;
  title: string;
  // Shown beside its title in the results, and searched
  note?: string;
}

interface Props {
  resources: Resource[];
  selectedIds: string[];
  // e.g. "Search existing links..."
  placeholder: string;
  onAdd: (id: string) => void;
  onRemove: (id: string) => void;
}

const MAX_RESULTS = 20;

// Attach existing links, or a product's lens mounts, by searching their titles
export default function ResourcePicker({ resources, selectedIds, placeholder, onAdd, onRemove }: Props) {
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const pickerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const closeOnOutsideClick = (e: MouseEvent) => {
      if (pickerRef.current && !pickerRef.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", closeOnOutsideClick);
    return () => document.removeEventListener("mousedown", closeOnOutsideClick);
  }, []);

  const titleOf = (id: string) => resources.find((resource) => resource.id === id)?.title ?? id;
  const lowerQuery = query.toLowerCase();
  const results = query
    ? resources
        .filter((resource) => !selectedIds.includes(resource.id))
        .filter((resource) => `${resource.title} ${resource.id} ${resource.note ?? ""}`.toLowerCase().includes(lowerQuery))
        .slice(0, MAX_RESULTS)
    : [];

  return (
    <>
      <div className="link-chips">
        {selectedIds.map((id) => (
          <span key={id} className="chip">
            {titleOf(id)}
            <button
              type="button"
              className="chip-remove"
              onClick={() => onRemove(id)}
              aria-label={`Remove ${titleOf(id)}`}
            >
              ×
            </button>
          </span>
        ))}
      </div>

      {resources.length > 0 && (
        <div className="link-picker" ref={pickerRef}>
          <input
            type="text"
            placeholder={placeholder}
            aria-label={placeholder}
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setOpen(true);
            }}
            onFocus={() => setOpen(true)}
          />
          {open && results.length > 0 && (
            <ul className="picker-dropdown">
              {results.map((resource) => (
                <li key={resource.id}>
                  <button
                    type="button"
                    onClick={() => {
                      onAdd(resource.id);
                      setQuery("");
                      setOpen(false);
                    }}
                  >
                    {resource.title}
                    {resource.note && <span className="picker-note"> {resource.note}</span>}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </>
  );
}
