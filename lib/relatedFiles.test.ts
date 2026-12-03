import { describe, it, expect } from "vitest";
import File from "./types/File";
import IaFile from "./types/IaFile";
import { relatedFilesFor } from "./relatedFiles";

const thumbnail = { webp: [], jpeg: [] };

const localFile = (title: string): File => ({ title, thumbnail });

const iaFile = (id: string, title: string, size?: number): IaFile => ({
  id,
  identifier: `repaircameras-${id}`,
  file: `${id}.pdf`,
  title,
  size,
  url: `/files/${id}/`,
  detailsUrl: "",
  downloadUrl: "",
  embedUrl: "",
  thumbnail,
});

describe("relatedFilesFor", () => {
  it("merges local and archived files into one list sorted by title", () => {
    const files = { "nikon/nikon-f3-parts-list": localFile("Nikon F3 Parts List") };
    const ia = {
      "nikon-f3-service-manual": iaFile("nikon-f3-service-manual", "Nikon F3 Service Manual"),
      "nikon-f3-exploded-diagram": iaFile("nikon-f3-exploded-diagram", "Nikon F3 Exploded Diagram"),
    };

    const result = relatedFilesFor(
      ["nikon/nikon-f3-parts-list"],
      files,
      ["nikon-f3-service-manual", "nikon-f3-exploded-diagram"],
      ia,
    );

    expect(result.map((entry) => entry.file.title)).toEqual([
      "Nikon F3 Exploded Diagram",
      "Nikon F3 Parts List",
      "Nikon F3 Service Manual",
    ]);
  });

  it("ignores case and orders numbers naturally", () => {
    const ia = {
      b: iaFile("b", "SPT Journal 1984, Part 10"),
      a: iaFile("a", "spt journal 1984, Part 2"),
      c: iaFile("c", "SPT Journal 1984, Part 1"),
    };

    expect(
      relatedFilesFor([], {}, ["b", "a", "c"], ia).map((entry) => entry.id),
    ).toEqual(["c", "a", "b"]);
  });

  it("keeps how each kind of file is linked", () => {
    const files = { "pentax/mx": localFile("Pentax MX Service Manual") };
    const ia = { "pentax-mx": iaFile("pentax-mx", "Pentax MX Parts List", 1234) };

    expect(relatedFilesFor(["pentax/mx"], files, ["pentax-mx"], ia)).toEqual([
      {
        id: "pentax-mx",
        url: "/files/pentax-mx/",
        file: ia["pentax-mx"],
        badge: "Internet Archive",
        size: 1234,
        newTab: false,
      },
      {
        id: "pentax/mx",
        url: "/files/pentax/mx.pdf",
        file: files["pentax/mx"],
        newTab: true,
      },
    ]);
  });

  it("throws when a referenced file doesn't exist", () => {
    expect(() => relatedFilesFor(["missing"], {}, [], {})).toThrow(
      "File not found: missing",
    );
    expect(() => relatedFilesFor([], {}, ["missing"], {})).toThrow(
      "Archived file not found: missing",
    );
  });
});
