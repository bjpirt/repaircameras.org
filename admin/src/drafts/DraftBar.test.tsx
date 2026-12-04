import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import DraftBar from "./DraftBar";
import { SessionProvider } from "../session";
import type { DraftContextValue } from "./DraftContext";

const draftState = vi.hoisted(() => ({ current: null as DraftContextValue | null }));

vi.mock("./DraftContext", () => ({
  useDraft: () => draftState.current,
}));

vi.mock("../config", () => ({
  config: { repoOwner: "test-owner", repoName: "test-repo", repoBranch: "main" },
}));

function renderBar(overrides: Partial<DraftContextValue> = {}) {
  draftState.current = {
    draft: { forkOwner: "contributor", branchName: "draft/2026-12-04-abcd" },
    source: { owner: "contributor", ref: "draft/2026-12-04-abcd" },
    commitMessages: ["Update camera: Nikon FE", "Add lens: Canon EF 24mm"],
    progress: null,
    hasUnsavedEdits: false,
    setHasUnsavedEdits: vi.fn(),
    submitted: null,
    dismissSubmitted: vi.fn(),
    saveChanges: vi.fn(),
    submit: vi.fn().mockResolvedValue({ number: 7, html_url: "https://github.com/pr/7" }),
    discard: vi.fn(),
    ...overrides,
  };
  render(
    <SessionProvider session={{ token: "token", username: "contributor" }}>
      <DraftBar />
    </SessionProvider>,
  );
  return draftState.current;
}

describe("DraftBar", () => {
  it("shows nothing without a draft", () => {
    renderBar({ draft: null });
    expect(screen.queryByLabelText("Your draft")).not.toBeInTheDocument();
  });

  it("lists the changes in the draft", () => {
    renderBar();
    expect(screen.getByText("Your draft: 2 changes")).toBeInTheDocument();
    expect(screen.getByText("Update camera: Nikon FE")).toBeInTheDocument();
    expect(screen.getByText("Add lens: Canon EF 24mm")).toBeInTheDocument();
  });

  it("submits with a suggested title the contributor can change", async () => {
    const user = userEvent.setup();
    const draft = renderBar();

    await user.click(screen.getByText("Submit for review"));
    const title = screen.getByLabelText("Pull request title");
    expect(title).toHaveValue("Update camera: Nikon FE and 1 more");

    await user.clear(title);
    await user.type(title, "Nikon and Canon fixes");
    await user.click(screen.getByText("Open pull request"));

    expect(draft.submit).toHaveBeenCalledWith(
      "Nikon and Canon fixes",
      expect.stringContaining("- Update camera: Nikon FE\n- Add lens: Canon EF 24mm"),
    );
  });

  it("won't submit while an editor has unsaved changes", () => {
    renderBar({ hasUnsavedEdits: true });
    expect(screen.getByText("Submit for review")).toBeDisabled();
  });

  it("shows an error when submitting fails", async () => {
    const user = userEvent.setup();
    renderBar({ submit: vi.fn().mockRejectedValue(new Error("Failed to create pull request: 422")) });

    await user.click(screen.getByText("Submit for review"));
    await user.click(screen.getByText("Open pull request"));

    expect(await screen.findByText("Failed to create pull request: 422")).toBeInTheDocument();
  });

  it("asks before discarding", async () => {
    const user = userEvent.setup();
    const draft = renderBar();

    await user.click(screen.getByText("Discard draft"));
    expect(draft.discard).not.toHaveBeenCalled();

    const dialog = screen.getByRole("alertdialog", { name: "Discard draft?" });
    await user.click(dialog.querySelector(".btn-danger")!);
    expect(draft.discard).toHaveBeenCalled();
  });

  it("links to the pull request once submitted", () => {
    renderBar({ draft: null, submitted: { number: 7, html_url: "https://github.com/pr/7" } });
    expect(screen.getByRole("link", { name: "pull request #7" })).toHaveAttribute("href", "https://github.com/pr/7");
  });
});
