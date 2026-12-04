import { useCallback, type ReactNode } from "react";

interface Props {
  // Object URL of the chosen image, or an existing thumbnail's URL
  preview: string | null;
  onChange: (blob: Blob, preview: string) => void;
  label?: string;
  // Extra guidance shown above the box, e.g. where to find an image
  hint?: ReactNode;
}

// Choose a thumbnail by pasting an image or picking a file
export default function ThumbnailInput({ preview, onChange, label = "Thumbnail", hint }: Props) {
  const choose = useCallback(
    (blob: Blob) => onChange(blob, URL.createObjectURL(blob)),
    [onChange],
  );

  const handlePaste = (e: React.ClipboardEvent) => {
    for (const item of e.clipboardData.items) {
      if (item.type.startsWith("image/")) {
        const blob = item.getAsFile();
        if (blob) {
          e.preventDefault();
          choose(blob);
        }
        return;
      }
    }
  };

  return (
    <div className="thumbnail-input">
      <span className="thumbnail-label">{label}</span>
      {hint && <p className="thumbnail-hint">{hint}</p>}
      <div className="thumbnail-paste-zone" onPaste={handlePaste} tabIndex={0}>
        {preview ? <img src={preview} alt={`${label} preview`} /> : <span>Paste image here or click to upload</span>}
        <input
          type="file"
          accept="image/*"
          aria-label={`Upload ${label.toLowerCase()}`}
          onChange={(e) => {
            const file = e.target.files?.[0];
            if (file) choose(file);
          }}
          className="thumbnail-file-input"
        />
      </div>
    </div>
  );
}
