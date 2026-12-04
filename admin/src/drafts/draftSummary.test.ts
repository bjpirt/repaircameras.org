import { describe, it, expect } from "vitest";
import { changeSubjects, newDraftBranchName, summarizeDraft } from "./draftSummary";

describe("newDraftBranchName", () => {
  it("names the branch after the date with a short suffix", () => {
    expect(newDraftBranchName(new Date("2026-12-04T10:00:00Z"), "k3x9")).toBe("draft/2026-12-04-k3x9");
  });

  it("makes a different suffix each time by default", () => {
    expect(newDraftBranchName()).not.toBe(newDraftBranchName());
  });
});

describe("changeSubjects", () => {
  it("lists each change once, in the order first saved", () => {
    expect(
      changeSubjects([
        "Update camera: Nikon FE",
        "Add lens: Canon EF 24mm f/2.8\n\nDetails",
        "Update camera: Nikon FE",
      ]),
    ).toEqual(["Update camera: Nikon FE", "Add lens: Canon EF 24mm f/2.8"]);
  });
});

describe("summarizeDraft", () => {
  it("titles a single change after it", () => {
    expect(summarizeDraft(["Update camera: Nikon FE"], "contributor").title).toBe("Update camera: Nikon FE");
  });

  it("titles several changes after the first and a count", () => {
    expect(
      summarizeDraft(["Add manufacturer: Tamron", "Add lens: Tamron SP 90mm", "Add lens: Tamron SP 500mm"], "c")
        .title,
    ).toBe("Add manufacturer: Tamron and 2 more");
  });

  it("lists the changes and credits the contributor", () => {
    expect(summarizeDraft(["Update camera: Nikon FE", "Add lens: Canon EF 24mm"], "contributor").body).toBe(
      [
        "## Changes",
        "- Update camera: Nikon FE",
        "- Add lens: Canon EF 24mm",
        "",
        "Submitted via the admin editor by @contributor.",
      ].join("\n"),
    );
  });

  it("passes on notes from commit message bodies", () => {
    const { body } = summarizeDraft(
      ["Add file: Pentax MX Service Manual\n\nShared at https://example.com/mx.pdf"],
      "contributor",
    );
    expect(body).toContain("## Notes for the reviewer\nShared at https://example.com/mx.pdf");
  });

  it("has a fallback title for an empty draft", () => {
    expect(summarizeDraft([], "contributor").title).toBe("Content updates");
  });
});
