import type { IndexedManufacturer } from "@shared/contentIndex";

const NEW_MANUFACTURER = "__new__";

interface Props {
  manufacturers: IndexedManufacturer[];
  selectedSlug: string;
  isNewManufacturer: boolean;
  newName: string;
  newSlug: string;
  onChoose: (manufacturer: IndexedManufacturer) => void;
  onStartNew: () => void;
  onNewNameChange: (name: string) => void;
  onNewSlugChange: (slug: string) => void;
}

// For a new page: pick the manufacturer from those in the section, or add one
export default function ManufacturerChooser({
  manufacturers,
  selectedSlug,
  isNewManufacturer,
  newName,
  newSlug,
  onChoose,
  onStartNew,
  onNewNameChange,
  onNewSlugChange,
}: Props) {
  const handleSelect = (value: string) => {
    if (value === NEW_MANUFACTURER) {
      onStartNew();
      return;
    }
    const manufacturer = manufacturers.find((m) => m.slug === value);
    if (manufacturer) onChoose(manufacturer);
  };

  return (
    <div className="field-group">
      <label>
        Manufacturer
        <select
          value={isNewManufacturer ? NEW_MANUFACTURER : selectedSlug}
          onChange={(e) => handleSelect(e.target.value)}
        >
          <option value="" disabled>
            Choose a manufacturer…
          </option>
          {manufacturers.map((m) => (
            <option key={m.slug} value={m.slug}>
              {m.name}
            </option>
          ))}
          <option value={NEW_MANUFACTURER}>A new manufacturer…</option>
        </select>
      </label>

      {isNewManufacturer && (
        <>
          <label>
            New manufacturer's name
            <input type="text" value={newName} onChange={(e) => onNewNameChange(e.target.value)} />
          </label>
          <label>
            New manufacturer's address
            <input
              type="text"
              value={newSlug}
              onChange={(e) => onNewSlugChange(e.target.value)}
              placeholder="e.g. tamron"
            />
          </label>
        </>
      )}
    </div>
  );
}
