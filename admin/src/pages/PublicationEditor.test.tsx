import { describe, it, expect, vi, beforeEach } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import PublicationEditor, { publicationErrors } from "./PublicationEditor";
import { fakeDraft, indexedFile, renderRoutes, testIndex } from "../test-utils";
import type { DraftContextValue } from "../drafts/DraftContext";
import type { FileChange } from "../services/github";
import { fetchPublicationEntry, pathExists } from "../services/github-content";

const draftState = vi.hoisted(() => ({ current: null as DraftContextValue | null }));
vi.mock("../drafts/DraftContext", () => ({ useDraft: () => draftState.current }));

vi.mock("../services/github-content", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../services/github-content")>()),
  fetchPublicationEntry: vi.fn(),
  pathExists: vi.fn(),
}));

vi.mock("../config", () => ({
  config: { repoOwner: "test-owner", repoName: "test-repo", repoBranch: "main" },
}));

const index = testIndex({
  publications: [{ id: "spt-journal", title: "SPT Journal" }],
  files: [
    indexedFile({ id: "spt-1980-07", title: "SPT Journal 1980, July-August", publication: "spt-journal", date: "1980-07", hasThumbnail: true }),
    indexedFile({ id: "spt-1972-05", title: "SPT Journal 1972, May-June", publication: "spt-journal", date: "1972-05", hasThumbnail: true }),
    indexedFile({ id: "unrelated", title: "Nikon FE Manual", hasThumbnail: false }),
  ],
});

const routes = [
  { path: "/publications/new", element: <PublicationEditor /> },
  { path: "/publications/:id", element: <PublicationEditor /> },
];

const saved = () => {
  const [changes, message] = vi.mocked(draftState.current!.saveChanges).mock.calls[0];
  const change = (changes as FileChange[])[0] as { path: string; text: string };
  return { path: change.path, json: JSON.parse(change.text), message };
};

beforeEach(() => {
  draftState.current = fakeDraft();
  vi.mocked(fetchPublicationEntry).mockReset().mockResolvedValue({
    title: "SPT Journal",
    description: "For repair technicians.",
  });
  vi.mocked(pathExists).mockReset().mockResolvedValue(false);
});

describe("publicationErrors", () => {
  it("needs a title, and a free, well-formed address for a new publication", () => {
    expect(publicationErrors({ title: "", description: "" }, null, new Set())).toEqual(["Title is required"]);
    expect(publicationErrors({ title: "SPT", description: "" }, "spt-journal", new Set(["spt-journal"]))).toEqual([
      'There\'s already a publication at "spt-journal"',
    ]);
    expect(publicationErrors({ title: "SPT", description: "" }, "SPT", new Set())).toEqual([
      "Address must be lowercase letters and numbers separated by hyphens",
    ]);
  });
});

describe("PublicationEditor", () => {
  it("lists the publication's issues, oldest first, with links to edit them", async () => {
    renderRoutes(routes, "/publications/spt-journal", { index });

    expect(await screen.findByDisplayValue("SPT Journal")).toBeInTheDocument();
    const issueLinks = screen.getAllByRole("link").filter((a) => a.getAttribute("href")?.startsWith("/files/"));
    expect(issueLinks.map((a) => a.textContent)).toEqual(["SPT Journal 1972, May-June", "SPT Journal 1980, July-August"]);
  });

  it("saves a new cover and description", async () => {
    const user = userEvent.setup();
    renderRoutes(routes, "/publications/spt-journal", { index });

    await user.selectOptions(await screen.findByLabelText("Cover"), "spt-1980-07");
    await user.type(screen.getByLabelText("Description"), " Published from 1972.");
    await user.click(screen.getByText("Save to draft"));

    await waitFor(() => expect(draftState.current!.saveChanges).toHaveBeenCalled());
    expect(saved()).toEqual({
      path: "site/_data/publications/spt-journal.json",
      json: { title: "SPT Journal", description: "For repair technicians. Published from 1972.", cover: "spt-1980-07" },
      message: "Update publication: SPT Journal",
    });
  });

  it("creates a publication and carries on editing it at its address", async () => {
    const user = userEvent.setup();
    renderRoutes(
      [
        { path: "/publications/new", element: <PublicationEditor /> },
        { path: "/publications/:id", element: <p>Now editing it</p> },
      ],
      "/publications/new",
      { index },
    );

    await user.type(screen.getByLabelText("Title"), "Camera Craftsman");
    expect(screen.getByLabelText("Address")).toHaveValue("camera-craftsman");
    await user.click(screen.getByText("Save to draft"));

    await waitFor(() => expect(draftState.current!.saveChanges).toHaveBeenCalled());
    expect(saved()).toMatchObject({
      path: "site/_data/publications/camera-craftsman.json",
      message: "Add publication: Camera Craftsman",
    });
    expect(pathExists).toHaveBeenCalledWith("test-token", { owner: "test-owner", ref: "main" }, "site/_data/publications/camera-craftsman.json");
    expect(await screen.findByText("Now editing it")).toBeInTheDocument();
  });

  it("won't create a publication that already exists", async () => {
    const user = userEvent.setup();
    renderRoutes(routes, "/publications/new", { index });

    await user.type(screen.getByLabelText("Title"), "SPT Journal");
    await user.click(screen.getByText("Save to draft"));

    expect(screen.getByText('There\'s already a publication at "spt-journal"')).toBeInTheDocument();
    expect(draftState.current!.saveChanges).not.toHaveBeenCalled();
  });
});
