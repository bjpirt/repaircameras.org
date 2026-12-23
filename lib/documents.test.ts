import { describe, it, expect } from "vitest";
import { documentId, parseProducts, publishedDocuments } from "./documents";
import type { LibraryRow } from "./schemas/libraryRow";

const row = (fields: Partial<LibraryRow> = {}): LibraryRow => ({
  FileID: "abc",
  State: "processed",
  ArchiveId: "repaircameras-nikon-f2-repair-manual",
  OutputPath: "cameras/Nikon/nikon-f2-repair-manual.pdf",
  Title: "Nikon F2 Repair Manual",
  Description: "Repair manual for the Nikon F2",
  Author: "Nikon",
  Pages: "12",
  ArchiveSize: "1234",
  DocType: "repair-manual",
  Series: "",
  IssueMonth: "",
  IssueLabel: "",
  Products: "nikon/f2",
  RelatedProducts: "",
  ...fields,
});

describe("publishedDocuments", () => {
  it("reads a published row as its file entry and products", () => {
    expect(publishedDocuments([row({ Products: "nikon/md-3", RelatedProducts: "nikon/f2, nikon/f3" })])).toEqual([{
      id: "nikon-f2-repair-manual",
      entry: {
        identifier: "repaircameras-nikon-f2-repair-manual",
        file: "nikon-f2-repair-manual.pdf",
        title: "Nikon F2 Repair Manual",
        description: "Repair manual for the Nikon F2",
        author: "Nikon",
        pages: 12,
        size: 1234,
      },
      products: ["nikon/md-3"],
      related: ["nikon/f2", "nikon/f3"],
      docType: "repair-manual",
    }]);
  });

  it("gives an issue its publication, date and label", () => {
    const [doc] = publishedDocuments([row({ Series: "spt-journal", IssueMonth: "1972-05",
      IssueLabel: "May-June" })]);
    expect(doc.entry).toMatchObject({ publication: "spt-journal", date: "1972-05", issue: "May-June" });
  });

  it("leaves out a series that isn't an issue's, and blank fields", () => {
    const [doc] = publishedDocuments([row({ Series: "national-camera", Description: "",
      Author: "", Pages: "", ArchiveSize: "" })]);
    expect(doc.entry).not.toHaveProperty("publication");
    expect(doc.entry).not.toHaveProperty("description");
    expect(doc.entry).not.toHaveProperty("author");
    expect(doc.entry).not.toHaveProperty("pages");
    expect(doc.entry).not.toHaveProperty("size");
  });

  it("shows only rows on the Internet Archive and linked", () => {
    const rows = ["new", "ready", "uploaded", "archived", "withdrawn", "processed", "corrected"]
      .map((State, n) => row({ State, ArchiveId: `repaircameras-x${n}` }));
    rows.push(row({ ArchiveId: "" }));
    expect(publishedDocuments(rows).map((d) => d.id)).toEqual(["x5", "x6"]);
  });
});

describe("documentId", () => {
  it("drops our prefix, and keeps another identifier as it is", () => {
    expect(documentId("repaircameras-pentax-mx-service-manual")).toBe("pentax-mx-service-manual");
    expect(documentId("chinon-ce-3-manual")).toBe("chinon-ce-3-manual");
  });
});

describe("parseProducts", () => {
  it("splits on commas and ignores blanks", () => {
    expect(parseProducts("nikon/md-3, nikon/f2")).toEqual(["nikon/md-3", "nikon/f2"]);
    expect(parseProducts("")).toEqual([]);
  });
});
