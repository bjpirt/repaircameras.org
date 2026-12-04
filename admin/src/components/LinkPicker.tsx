import { useEffect, useRef, useState } from "react";
import type { IndexedLink } from "@shared/contentIndex";

interface Props {
  links: IndexedLink[];
  selectedIds: string[];
  onAdd: (id: string) => void;
  onRemove: (id: string) => void;
}

const MAX_RESULTS = 20;

// Attach existing links (videos, articles) to a page by searching their titles
export default function LinkPicker({ links, selectedIds, onAdd, onRemove }: Props) {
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

  const titleOf = (id: string) => links.find((link) => link.id === id)?.title ?? id;
  const lowerQuery = query.toLowerCase();
  const results = query
    ? links
        .filter((link) => !selectedIds.includes(link.id))
        .filter((link) => `${link.title} ${link.id}`.toLowerCase().includes(lowerQuery))
        .slice(0, MAX_RESULTS)
    : [];

  return (
    <>
      <div className="link-chips">
        {selectedIds.map((id) => (
          <span key={id} className="pdf-chip">
            {titleOf(id)}
            <button
              type="button"
              className="pdf-chip-remove"
              onClick={() => onRemove(id)}
              aria-label={`Remove ${titleOf(id)}`}
            >
              ×
            </button>
          </span>
        ))}
      </div>

      {links.length > 0 && (
        <div className="link-picker" ref={pickerRef}>
          <input
            type="text"
            placeholder="Search existing links..."
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setOpen(true);
            }}
            onFocus={() => setOpen(true)}
          />
          {open && results.length > 0 && (
            <ul className="pdf-picker-dropdown">
              {results.map((link) => (
                <li key={link.id}>
                  <button
                    type="button"
                    onClick={() => {
                      onAdd(link.id);
                      setQuery("");
                      setOpen(false);
                    }}
                  >
                    {link.title}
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
