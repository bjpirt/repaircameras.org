import { describe, it, expect } from "vitest";
import { checkReferences } from "./references";

const page = (path: string, relatedArchives: string[] = [], relatedLinks: string[] = []) => ({
  path,
  relatedArchives,
  relatedLinks,
});

describe("checkReferences", () => {
  it("passes when every reference exists", () => {
    expect(
      checkReferences([page("fe.md", ["fe-manual"], ["fe-video"])], [{ id: "fe-manual" }], ["fe-video"]),
    ).toEqual({ broken: [], unused: [] });
  });

  it("reports files and links that don't exist", () => {
    expect(checkReferences([page("fe.md", ["missing-file"], ["missing-link"])], [], []).broken).toEqual([
      'fe.md lists file "missing-file", which isn\'t in site/_data/ia',
      'fe.md lists link "missing-link", which isn\'t in site/_data/links',
    ]);
  });

  it("reports files nothing lists, except publication issues", () => {
    const { unused } = checkReferences(
      [page("fe.md", ["fe-manual"])],
      [{ id: "fe-manual" }, { id: "spare" }, { id: "issue", publication: "spt-journal" }],
      [],
    );
    expect(unused).toEqual(["site/_data/ia/spare.json isn't listed on any page"]);
  });
});
