import { describe, it, expect, vi, beforeEach } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import MakeEditor from "./MakeEditor";
import { fakeDraft, renderRoutes } from "../test-utils";
import type { DraftContextValue } from "../drafts/DraftContext";
import { fetchMakeRecord } from "../services/github-content";

const draftState = vi.hoisted(() => ({ current: null as DraftContextValue | null }));
vi.mock("../drafts/DraftContext", () => ({ useDraft: () => draftState.current }));

vi.mock("../services/github-content", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../services/github-content")>()),
  fetchMakeRecord: vi.fn(),
}));

vi.mock("../config", () => ({
  config: { repoOwner: "test-owner", repoName: "test-repo", repoBranch: "main" },
}));

const routes = [{ path: "/products/:make", element: <MakeEditor /> }];

beforeEach(() => {
  draftState.current = fakeDraft();
  vi.mocked(fetchMakeRecord).mockReset().mockResolvedValue({ name: "Nikon", aliases: ["Nikkormat"], body: "" });
});

describe("MakeEditor", () => {
  it("renames the make, keeping its address", async () => {
    const user = userEvent.setup();
    renderRoutes(routes, "/products/nikon");
    const name = await screen.findByDisplayValue("Nikon");
    await user.clear(name);
    await user.type(name, "Nippon Kogaku");
    await user.click(screen.getByText("Save to draft"));

    await waitFor(() => expect(draftState.current!.saveChanges).toHaveBeenCalled());
    const [changes, message] = vi.mocked(draftState.current!.saveChanges).mock.calls[0];
    expect(message).toBe("Rename make: Nikon to Nippon Kogaku");
    expect(changes).toEqual([
      { path: "data/makes/nikon.md", text: "---\nname: Nippon Kogaku\naliases:\n  - Nikkormat\n---\n\n\n" },
    ]);
  });

  it("lists its products by type", async () => {
    renderRoutes(routes, "/products/nikon");
    expect(await screen.findByRole("heading", { name: "Film cameras" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "F55" })).toHaveAttribute("href", "/products/nikon/f55");
  });

  it("requires a name", async () => {
    const user = userEvent.setup();
    renderRoutes(routes, "/products/nikon");
    await user.clear(await screen.findByDisplayValue("Nikon"));
    await user.click(screen.getByText("Save to draft"));
    expect(await screen.findByText("Name is required")).toBeInTheDocument();
  });
});
