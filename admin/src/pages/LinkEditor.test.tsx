import { describe, it, expect, vi, beforeEach } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import LinkEditor from "./LinkEditor";
import { fakeDraft, renderRoutes } from "../test-utils";
import type { DraftContextValue } from "../drafts/DraftContext";
import { fetchLinkEntry } from "../services/github-content";

const draftState = vi.hoisted(() => ({ current: null as DraftContextValue | null }));
vi.mock("../drafts/DraftContext", () => ({ useDraft: () => draftState.current }));

vi.mock("../services/github-content", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../services/github-content")>()),
  fetchLinkEntry: vi.fn(),
}));

vi.mock("../config", () => ({
  config: { repoOwner: "test-owner", repoName: "test-repo", repoBranch: "main" },
}));

const routes = [{ path: "/links/:id", element: <LinkEditor /> }];

beforeEach(() => {
  draftState.current = fakeDraft();
  vi.mocked(fetchLinkEntry).mockReset().mockResolvedValue({
    title: "Pentax K1000 repair",
    url: "https://youtube.com/watch?v=x",
    description: "",
  });
});

describe("LinkEditor", () => {
  it("saves changes to the link", async () => {
    const user = userEvent.setup();
    renderRoutes(routes, "/links/pentax-k1000-youtube");
    const title = await screen.findByDisplayValue("Pentax K1000 repair");
    await user.clear(title);
    await user.type(title, "Pentax K1000 shutter repair");

    await user.click(screen.getByText("Save to draft"));

    await waitFor(() => expect(draftState.current!.saveChanges).toHaveBeenCalled());
    const [changes, message] = vi.mocked(draftState.current!.saveChanges).mock.calls[0];
    expect(message).toBe("Update link: Pentax K1000 shutter repair");
    expect(changes.map((c) => c.path)).toEqual(["site/_data/links/pentax-k1000-youtube.json"]);
    expect(await screen.findByText(/Saved to your draft\./)).toBeInTheDocument();
  });

  it("replaces the thumbnail when a new one is chosen", async () => {
    const user = userEvent.setup();
    renderRoutes(routes, "/links/pentax-k1000-youtube");
    await screen.findByDisplayValue("Pentax K1000 repair");

    await user.upload(screen.getByLabelText("Upload new thumbnail (optional)"), new File(["jpg"], "t.jpg", { type: "image/jpeg" }));
    await user.click(screen.getByText("Save to draft"));

    await waitFor(() => expect(draftState.current!.saveChanges).toHaveBeenCalled());
    const [changes] = vi.mocked(draftState.current!.saveChanges).mock.calls[0];
    expect(changes.map((c) => c.path)).toContain("site/_data/links/pentax-k1000-youtube.jpg");
  });

  it("requires a full web address", async () => {
    const user = userEvent.setup();
    renderRoutes(routes, "/links/pentax-k1000-youtube");
    const url = await screen.findByDisplayValue("https://youtube.com/watch?v=x");
    await user.clear(url);
    await user.type(url, "youtube");

    await user.click(screen.getByText("Save to draft"));

    expect(screen.getByText("URL must be a full web address")).toBeInTheDocument();
    expect(draftState.current!.saveChanges).not.toHaveBeenCalled();
  });
});
