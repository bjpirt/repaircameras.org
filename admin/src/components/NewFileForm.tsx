import type { NewFileField, NewFileFormState } from "../pages/itemEditorReducer";
import { formatFileSize } from "@shared/formatSize";
import ThumbnailInput from "./ThumbnailInput";

interface Props {
  file: NewFileFormState;
  index: number;
  onUpdate: (field: NewFileField, value: string) => void;
  onLookUp: () => void;
  onSetThumbnail: (blob: Blob, preview: string) => void;
  onRemove: () => void;
}

// A file being added to a page, either from its Internet Archive link or from
// a link to where the contributor has shared it
export default function NewFileForm({ file, index, onUpdate, onLookUp, onSetThumbnail, onRemove }: Props) {
  const isArchive = file.source === "archive";
  const showDetails = !isArchive || file.lookup === "found";

  return (
    <div className="link-creator" aria-label={`New file ${index + 1}`}>
      <div className="link-creator-header">
        <strong>
          New file {index + 1}: {isArchive ? "on the Internet Archive" : "shared elsewhere"}
        </strong>
        <button type="button" className="btn-icon btn-danger" onClick={onRemove} aria-label="Remove new file">
          ×
        </button>
      </div>

      <div className="link-creator-fields">
        {isArchive ? (
          <>
            <label>
              Internet Archive link
              <div className="new-file-lookup">
                <input
                  type="text"
                  value={file.archiveInput}
                  placeholder="https://archive.org/details/..."
                  onChange={(e) => onUpdate("archiveInput", e.target.value)}
                />
                <button
                  type="button"
                  className="btn-secondary btn-small"
                  disabled={file.lookup === "looking-up" || !file.archiveInput.trim()}
                  onClick={onLookUp}
                >
                  {file.lookup === "looking-up" ? "Looking up..." : "Look up"}
                </button>
              </div>
            </label>
            {file.lookupError && <p className="field-error">{file.lookupError}</p>}
            {file.found && (
              <p className="field-hint-neutral">
                Found {file.found.file}
                {file.found.size ? ` (${formatFileSize(file.found.size)})` : ""}
              </p>
            )}
          </>
        ) : (
          <>
            <label>
              Shared link
              <input
                type="text"
                value={file.sharedUrl}
                placeholder="https://drive.google.com/..."
                onChange={(e) => onUpdate("sharedUrl", e.target.value)}
              />
            </label>
            <p className="field-hint-neutral">
              Make sure anyone with the link can download it. A maintainer uploads it to the
              Internet Archive before your changes go live.
            </p>
          </>
        )}

        {showDetails && (
          <>
            <label>
              Title
              <input type="text" value={file.title} onChange={(e) => onUpdate("title", e.target.value)} />
            </label>
            <label>
              Description
              <textarea value={file.description} rows={2} onChange={(e) => onUpdate("description", e.target.value)} />
            </label>
            <label>
              ID
              <input
                type="text"
                value={file.id}
                placeholder="e.g. pentax-mx-service-manual"
                onChange={(e) => onUpdate("id", e.target.value)}
              />
            </label>
            <ThumbnailInput
              label="Thumbnail (optional)"
              preview={file.thumbnailPreview}
              onChange={onSetThumbnail}
              hint="A picture of the cover. Without one the site shows a placeholder."
            />
          </>
        )}
      </div>
    </div>
  );
}
