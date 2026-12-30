import { describe, expect, it } from "vitest";
import { resourceInfo } from "./resourceInfo";

describe("resourceInfo", () => {
  it("joins the author and the file's pages and size", () => {
    expect(resourceInfo({ author: "Rick Oleson", pages: 12, size: 4404019 }))
      .toBe("Rick Oleson | 12 page PDF 4.2 MB");
  });

  it("starts with the kind of document when it's given", () => {
    expect(resourceInfo({ kind: "Parts List", author: "Nikon", pages: 2 })).toBe("Parts List | Nikon | 2 page PDF");
  });

  it("leaves out what isn't known", () => {
    expect(resourceInfo({ author: "Argus", size: 113664 })).toBe("Argus | PDF 111 KB");
    expect(resourceInfo({ pages: 1 })).toBe("1 page PDF");
    expect(resourceInfo({ pages: 3, size: 2048 })).toBe("3 page PDF 2 KB");
    expect(resourceInfo({ author: "Nikon" })).toBe("Nikon");
  });

  it("has no line for a card with none of them", () => {
    expect(resourceInfo({})).toBeUndefined();
  });
});
