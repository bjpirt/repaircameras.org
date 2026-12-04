import { describe, it, expect, beforeEach, vi } from "vitest";
import { forgetDraft, loadDraft, storeDraft } from "./draftStorage";

const draft = { forkOwner: "contributor", branchName: "draft/2026-12-04-abcd" };

beforeEach(() => {
  localStorage.clear();
  vi.restoreAllMocks();
});

describe("draftStorage", () => {
  it("remembers a draft per contributor", () => {
    storeDraft("Contributor", draft);
    expect(loadDraft("contributor")).toEqual(draft);
    expect(loadDraft("someone-else")).toBeNull();
  });

  it("forgets a draft", () => {
    storeDraft("contributor", draft);
    forgetDraft("contributor");
    expect(loadDraft("contributor")).toBeNull();
  });

  it("ignores stored data that isn't a draft", () => {
    localStorage.setItem("rc_admin_draft:contributor", JSON.stringify({ branchName: 3 }));
    expect(loadDraft("contributor")).toBeNull();
    localStorage.setItem("rc_admin_draft:contributor", "not json");
    expect(loadDraft("contributor")).toBeNull();
  });

  it("carries on when storage is unavailable", () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("blocked");
    });

    expect(() => storeDraft("contributor", draft)).not.toThrow();
    expect(loadDraft("contributor")).toBeNull();
  });
});
