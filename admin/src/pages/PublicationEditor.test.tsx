import { describe, it, expect, vi, beforeEach } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import PublicationEditor, { publicationErrors } from "./PublicationEditor";
import { fakeDraft, indexedFile, renderRoutes, testIndex } from "../test-utils";
import type { DraftContextValue } from "../drafts/DraftContext";
import type { FileChange } from "../services/github";
import { fetchSeriesRecord } from "../services/github-content";

const draftState = vi.hoisted(() => ({ current: null as DraftContextValue | null }));
vi.mock("../drafts/DraftContext", () => ({ useDraft: () => draftState.current }));

vi.mock("../services/github-content", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../services/github-content")>()),
  fetchSeriesRecord: vi.fn(),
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

const routes = [{ path: "/publications/:id", element: <PublicationEditor /> }];

const saved = () => {
  const [changes, message] = vi.mocked(draftState.current!.saveChanges).mock.calls[0];
  const change = (changes as FileChange[])[0] as { path: string; text: string };
  return { path: change.path, text: change.text, message };
};

beforeEach(() => {
  draftState.current = fakeDraft();
  vi.mocked(fetchSeriesRecord).mockReset().mockResolvedValue({
    title: "SPT Journal",
    hint: "SPT Journal issues",
    docTypes: ["issue"],
    kind: "periodical",
    importer: { folder: "spt-journal", issueProse: "SPT Journal" },
    body: "For repair technicians.",
  });
});

describe("publicationErrors", () => {
  it("needs a title", () => {
    expect(publicationErrors({ title: " " })).toEqual(["Title is required"]);
    expect(publicationErrors({ title: "SPT" })).toEqual([]);
  });
});

describe("PublicationEditor", () => {
  it("lists the publication's issues, oldest first, with links to them", async () => {
    renderRoutes(routes, "/publications/spt-journal", { index });

    expect(await screen.findByDisplayValue("SPT Journal")).toBeInTheDocument();
    const issueLinks = screen.getAllByRole("link").filter((a) => a.getAttribute("href")?.startsWith("/files/"));
    expect(issueLinks.map((a) => a.textContent)).toEqual(["SPT Journal 1972, May-June", "SPT Journal 1980, July-August"]);
  });

  it("saves a new cover and description to the series record, keeping the importer's fields", async () => {
    const user = userEvent.setup();
    renderRoutes(routes, "/publications/spt-journal", { index });

    await user.selectOptions(await screen.findByLabelText("Cover"), "spt-1980-07");
    await user.type(screen.getByLabelText("Description"), " Published from 1972.");
    await user.click(screen.getByText("Save to draft"));

    await waitFor(() => expect(draftState.current!.saveChanges).toHaveBeenCalled());
    expect(saved()).toEqual({
      path: "data/series/spt-journal.md",
      text:
        "---\ntitle: SPT Journal\nhint: SPT Journal issues\ndocTypes:\n  - issue\nkind: periodical\n" +
        "importer:\n  folder: spt-journal\n  issueProse: SPT Journal\ncover: spt-1980-07\n---\n\n" +
        "For repair technicians. Published from 1972.\n",
      message: "Update publication: SPT Journal",
    });
  });

  it("won't save without a title", async () => {
    const user = userEvent.setup();
    renderRoutes(routes, "/publications/spt-journal", { index });

    await user.clear(await screen.findByLabelText("Title"));
    await user.click(screen.getByText("Save to draft"));

    expect(screen.getByText("Title is required")).toBeInTheDocument();
    expect(draftState.current!.saveChanges).not.toHaveBeenCalled();
  });

  it("says when there's no such series", async () => {
    vi.mocked(fetchSeriesRecord).mockRejectedValue(new Error("There's no series at data/series/x.md"));
    renderRoutes(routes, "/publications/x", { index });

    expect(await screen.findByText("There's no series at data/series/x.md")).toBeInTheDocument();
  });
});
