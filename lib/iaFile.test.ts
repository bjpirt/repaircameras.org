import { describe, it, expect } from "vitest";
import { toIaFile } from "./iaFile";
import { NO_THUMBNAIL } from "./thumbnails";

describe("toIaFile", () => {
  it("adds the site and archive.org URLs to an entry", () => {
    const entry = {
      identifier: "repaircameras-pentax-mx-service-manual",
      file: "pentax-mx-service-manual.pdf",
      title: "Pentax MX Service Manual",
      size: 1234,
    };

    expect(toIaFile("pentax-mx-service-manual", entry, NO_THUMBNAIL)).toEqual({
      ...entry,
      id: "pentax-mx-service-manual",
      url: "/files/pentax-mx-service-manual/",
      detailsUrl: "https://archive.org/details/repaircameras-pentax-mx-service-manual",
      downloadUrl:
        "https://archive.org/download/repaircameras-pentax-mx-service-manual/pentax-mx-service-manual.pdf",
      embedUrl: "https://archive.org/embed/repaircameras-pentax-mx-service-manual",
      thumbnail: NO_THUMBNAIL,
    });
  });
});
