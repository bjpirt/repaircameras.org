import { describe, it, expect } from "vitest";
import { relatedFilesFor } from "./relatedFiles";
import { toIaFile } from "./iaFile";
import { NO_THUMBNAIL } from "./thumbnails";

const iaFile = (id: string, title: string) =>
  toIaFile(id, { identifier: `repaircameras-${id}`, file: `${id}.pdf`, title }, NO_THUMBNAIL);

describe("relatedFilesFor", () => {
  it("returns the page's files sorted by title", () => {
    const ia = {
      manual: iaFile("manual", "Nikon F3 Service Manual"),
      diagram: iaFile("diagram", "Nikon F3 Exploded Diagram"),
      parts: iaFile("parts", "nikon F3 Parts List"),
    };

    expect(relatedFilesFor(["manual", "diagram", "parts"], ia).map((f) => f.id)).toEqual([
      "diagram",
      "parts",
      "manual",
    ]);
  });

  it("orders numbers naturally", () => {
    const ia = {
      b: iaFile("b", "SPT Journal 1984, Part 10"),
      a: iaFile("a", "SPT Journal 1984, Part 2"),
    };
    expect(relatedFilesFor(["b", "a"], ia).map((f) => f.id)).toEqual(["a", "b"]);
  });

  it("throws when a referenced file doesn't exist", () => {
    expect(() => relatedFilesFor(["missing"], {})).toThrow("Archived file not found: missing");
  });
});
