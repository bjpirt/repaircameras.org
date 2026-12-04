import { describe, it, expect, vi, beforeEach } from "vitest";
import { act, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { SessionProvider } from "../session";
import { DraftProvider, useDraft } from "./DraftContext";
import { loadDraft, storeDraft } from "./draftStorage";
import { commitToBranch, createPullRequest, listBranchCommits } from "../services/github";

vi.mock("../services/github", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../services/github")>()),
  commitToBranch: vi.fn(),
  createPullRequest: vi.fn(),
  listBranchCommits: vi.fn(),
}));

vi.mock("../config", () => ({
  config: { repoOwner: "test-owner", repoName: "test-repo", repoBranch: "main" },
}));

const wrapper = ({ children }: { children: ReactNode }) => (
  <SessionProvider session={{ token: "token", username: "contributor" }}>
    <DraftProvider>{children}</DraftProvider>
  </SessionProvider>
);

const existingDraft = { forkOwner: "contributor", branchName: "draft/2026-12-01-old1" };
const change = { path: "site/cameras/nikon/fe.md", text: "---\n---\n" };

beforeEach(() => {
  localStorage.clear();
  vi.mocked(commitToBranch).mockReset();
  vi.mocked(createPullRequest).mockReset();
  vi.mocked(listBranchCommits).mockReset();
  vi.mocked(listBranchCommits).mockResolvedValue([]);
});

describe("DraftProvider", () => {
  it("reads from upstream main until there's a draft", () => {
    const { result } = renderHook(() => useDraft(), { wrapper });
    expect(result.current.draft).toBeNull();
    expect(result.current.source).toEqual({ owner: "test-owner", ref: "main" });
  });

  it("starts a draft branch on the first save and reads from it afterwards", async () => {
    vi.mocked(commitToBranch).mockResolvedValue({ forkOwner: "contributor", branchName: "draft/2026-12-04-new1" });
    const { result } = renderHook(() => useDraft(), { wrapper });

    await act(() => result.current.saveChanges([change], "Update camera: Nikon FE"));

    const [, username, request] = vi.mocked(commitToBranch).mock.calls[0];
    expect(username).toBe("contributor");
    expect(request).toMatchObject({
      existingForkOwner: null,
      existingBranchName: null,
      changes: [change],
      message: "Update camera: Nikon FE",
    });
    expect(request.newBranchName).toMatch(/^draft\/\d{4}-\d{2}-\d{2}-/);
    expect(result.current.source).toEqual({ owner: "contributor", ref: "draft/2026-12-04-new1" });
    expect(result.current.commitMessages).toEqual(["Update camera: Nikon FE"]);
    expect(loadDraft("contributor")).toEqual({ forkOwner: "contributor", branchName: "draft/2026-12-04-new1" });
  });

  it("adds later saves to the same draft", async () => {
    storeDraft("contributor", existingDraft);
    vi.mocked(commitToBranch).mockResolvedValue(existingDraft);
    const { result } = renderHook(() => useDraft(), { wrapper });

    await act(() => result.current.saveChanges([change], "Update camera: Nikon FE"));

    expect(vi.mocked(commitToBranch).mock.calls[0][2]).toMatchObject({
      existingForkOwner: "contributor",
      existingBranchName: "draft/2026-12-01-old1",
    });
  });

  it("loads the changes already in a remembered draft", async () => {
    storeDraft("contributor", existingDraft);
    vi.mocked(listBranchCommits).mockResolvedValue(["Add lens: Canon EF 24mm"]);

    const { result } = renderHook(() => useDraft(), { wrapper });

    await waitFor(() => expect(result.current.commitMessages).toEqual(["Add lens: Canon EF 24mm"]));
    expect(listBranchCommits).toHaveBeenCalledWith("token", "contributor", "draft/2026-12-01-old1");
  });

  it("keeps changes saved before a remembered draft's list arrives", async () => {
    storeDraft("contributor", existingDraft);
    let resolveCommits: (messages: string[]) => void = () => {};
    vi.mocked(listBranchCommits).mockReturnValue(new Promise((resolve) => (resolveCommits = resolve)));
    vi.mocked(commitToBranch).mockResolvedValue(existingDraft);
    const { result } = renderHook(() => useDraft(), { wrapper });

    await act(() => result.current.saveChanges([change], "Update camera: Nikon FE"));
    await act(async () => resolveCommits(["Add lens: Canon EF 24mm"]));

    expect(result.current.commitMessages).toEqual(["Add lens: Canon EF 24mm", "Update camera: Nikon FE"]);
  });

  it("forgets a remembered draft whose branch has gone", async () => {
    storeDraft("contributor", existingDraft);
    vi.mocked(listBranchCommits).mockResolvedValue(null);

    const { result } = renderHook(() => useDraft(), { wrapper });

    await waitFor(() => expect(result.current.draft).toBeNull());
    expect(loadDraft("contributor")).toBeNull();
  });

  it("submits the draft as a pull request and starts afresh", async () => {
    storeDraft("contributor", existingDraft);
    const pr = { number: 7, html_url: "https://github.com/test-owner/test-repo/pull/7" };
    vi.mocked(createPullRequest).mockResolvedValue(pr);
    const { result } = renderHook(() => useDraft(), { wrapper });

    await act(async () => {
      await result.current.submit("Update camera: Nikon FE", "Body");
    });

    expect(createPullRequest).toHaveBeenCalledWith(
      "token",
      "Update camera: Nikon FE",
      "Body",
      "contributor:draft/2026-12-01-old1",
      "main",
    );
    expect(result.current.submitted).toEqual(pr);
    expect(result.current.draft).toBeNull();
    expect(loadDraft("contributor")).toBeNull();
  });

  it("keeps the draft when submitting fails", async () => {
    storeDraft("contributor", existingDraft);
    vi.mocked(createPullRequest).mockRejectedValue(new Error("Failed to create pull request: 422"));
    const { result } = renderHook(() => useDraft(), { wrapper });

    await act(async () => {
      await expect(result.current.submit("Title", "Body")).rejects.toThrow("422");
    });

    expect(result.current.draft).toEqual(existingDraft);
  });

  it("discards the draft without touching GitHub", () => {
    storeDraft("contributor", existingDraft);
    const { result } = renderHook(() => useDraft(), { wrapper });

    act(() => result.current.discard());

    expect(result.current.draft).toBeNull();
    expect(loadDraft("contributor")).toBeNull();
    expect(commitToBranch).not.toHaveBeenCalled();
  });
});
